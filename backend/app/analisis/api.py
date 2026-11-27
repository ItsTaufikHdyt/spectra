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
       p.peringatan, p.waktu_selesai, p.waktu_verifikasi, p.menggantikan_proses_id, p.hash_target,
       lb.id AS lapisan_id, lb.judul AS lapisan, lb.subkategori, lb.sifat, lb.skala, lb.periode_label, lb.periode_parsial,
       vb.hash AS versi_hash, vb.waktu_ambil, lt.judul AS target,
       (SELECT max(n.waktu_ambil) FROM analisis.versi_lapisan n WHERE n.lapisan_id = lb.id AND n.status = 'aktif' AND n.id > vb.id) AS sumber_diperbarui
FROM analisis.proses p
JOIN analisis.versi_lapisan vb ON vb.id = p.versi_bahaya_id JOIN analisis.lapisan lb ON lb.id = vb.lapisan_id
LEFT JOIN analisis.versi_lapisan vt ON vt.id = p.versi_target_id LEFT JOIN analisis.lapisan lt ON lt.id = vt.lapisan_id
"""
_TAMPAK = "p.status = 'terverifikasi' AND lb.status_kategori = 'terverifikasi' AND (p.versi_target_id IS NULL OR lt.status_kategori = 'terverifikasi')"


def _label(p: dict) -> dict:
    objek = "Bangunan" if p["jenis_target"] == "bangunan" else p["target"]
    label = (f"{objek} di area genangan tercatat (periode {p['periode_label']})" if p["sifat"] == "kejadian" else f"{objek} di zona {p['lapisan']}")
    skala = f"{p['skala']:,}".replace(",", ".") if p["skala"] else "tidak diketahui"
    return {"judul": f"Analisis: {p['lapisan']} × {p['target'] or 'Bangunan 3D'}", "label": label,
            "catatan": f"Berdasarkan poligon geoportal skala 1:{skala}; per bangunan bersifat indikatif, bukan hasil survei lapangan."}


_INTERNAL = ("peringatan", "hash_target", "versi_bahaya_id", "versi_target_id", "versi_wilayah_id", "menggantikan_proses_id")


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
_GABUNGAN = ("SELECT g.id, g.jenis, g.judul, g.proses_ids, g.ambang::float8 AS ambang, g.status, g.waktu_dibuat, g.waktu_verifikasi "
             "FROM analisis.gabungan g ")


def _daftar(conn, admin_: bool, gid: int | None = None) -> list[dict]:
    q = _GABUNGAN.replace(" FROM", f", {_UTUH} AS utuh FROM") + "WHERE (%(g)s::int IS NULL OR g.id = %(g)s)"
    hasil = _baris(conn.execute(q + ("" if admin_ else " AND g.status = 'terverifikasi'") + " ORDER BY g.id DESC", {"g": gid}))
    return [x if admin_ or x.pop("utuh") else {"id": x["id"], "status": DIPERBARUI} for x in hasil]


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
            "l.pemetaan_atribut, v.id AS versi_id, v.hash AS versi_hash, v.waktu_ambil, v.jumlah_fitur, "
            "(SELECT max(h.id) FROM analisis.versi_lapisan h WHERE h.lapisan_id = l.id AND h.status = 'ditahan') AS versi_ditahan_id "
            "FROM analisis.lapisan l LEFT JOIN LATERAL (SELECT * FROM analisis.versi_lapisan v WHERE v.lapisan_id = l.id AND v.status = 'aktif' "
            "ORDER BY v.id DESC LIMIT 1) v ON true "
            "WHERE (%(k)s::text IS NULL OR l.kategori = %(k)s) AND (%(s)s::text IS NULL OR l.sifat = %(s)s) "
            "AND (%(a)s OR l.status_kategori = 'terverifikasi') ORDER BY l.kategori, l.periode_mulai, l.judul", {"k": kategori, "s": sifat, "a": admin_}))
    if not admin_:
        for x in lapisan:
            del x["pemetaan_atribut"], x["versi_ditahan_id"], x["versi_id"]
    return {"lapisan": lapisan}


@publik.get("/proses")
def daftar_proses(admin_: Peran, status: Literal["antre", "berjalan", "draf", "terverifikasi", "diarsipkan", "gagal"] | None = None):
    with buka(admin_) as c:
        q = f"{_PROSES} WHERE (%(s)s::text IS NULL OR p.status = %(s)s)" + ("" if admin_ else f" AND {_TAMPAK}") + " ORDER BY p.id DESC"
        return {"proses": [_keluar({**p, **_label(p)}, admin_) for p in _baris(c.execute(q, {"s": status}))]}


@publik.get("/proses/{pid}/ringkasan")
def ringkasan(pid: Id, admin_: Peran, ambang: Literal["1", "10", "25", "50"] = "10"):
    with buka(admin_) as c:
        p = _proses(c, pid, admin_)
        angka = hitung.ringkasan(c, pid, ambang=int(ambang))
        kel_ok, rt_ok = _wilayah_tampak(c, p["versi_wilayah_id"], admin_)
    if "wilayah" in angka:
        for tingkat, boleh in (("kecamatan", kel_ok), ("kelurahan", kel_ok), ("rt", rt_ok)):
            if not boleh:
                angka["wilayah"][tingkat] = []
    if "bersinggungan" not in angka:  # antre/gagal: status saja, tanpa angka
        return {"id": pid, "status": p["status"], "judul": p["judul"], **({"peringatan": p["peringatan"]} if admin_ else {})}
    return {**_keluar(p, admin_), **angka}


def _objek_sql(*, kelurahan: bool = False) -> str:
    return ("SELECT o.id_target AS id, o.zona_keyakinan AS zona, o.persen, o.luas_tumpang_m2, o.panjang_tumpang_m, o.pusat_di_dalam, o.kelas, "
            "CASE WHEN %(kel_ok)s THEN w.kelurahan END AS kelurahan, CASE WHEN %(kel_ok)s THEN w.kecamatan END AS kecamatan, CASE WHEN %(rt_ok)s THEN w.rt END AS rt "
            "FROM analisis.hasil_objek o LEFT JOIN analisis.wilayah_bangunan w ON w.versi_wilayah_id = %(vw)s::int AND w.id_bangunan = o.id_target "
            "WHERE o.proses_id = %(pid)s AND (o.zona_keyakinan = 'sekitar' OR o.persen IS NULL OR o.persen >= %(ambang)s::float8 - 1e-9) "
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
    return {"proses_id": pid, "status": p["status"], "ambang": ambang, "halaman": halaman, "per_halaman": HALAMAN, "total": total, "objek": isi}


@publik.get("/proses/{pid}/warna")
def warna(pid: Id, admin_: Peran, ambang: Ambang = 10):
    """{id: [zona, persen, [kelas]]}"""
    with buka(admin_) as c:
        p = _proses(c, pid, admin_, selesai=True)
        baris = _semua_objek(c, p, ambang, admin_)
    return {"proses_id": pid, "status": p["status"], "ambang": ambang, "objek": {r[0]: [r[1], None if r[2] is None else round(r[2], 1), r[6]] for r in baris}}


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
    kolom = ["id", "zona", "persen", "luas_tumpang_m2", "panjang_tumpang_m", "pusat_di_dalam", "kelas", "kelurahan", "kecamatan", "rt",
             "proses_id", "status", "lapisan", "versi_hash", "waktu_ambil", "ambang", "catatan"]
    asal = (pid, p["status"], p["lapisan"], p["versi_hash"], p["waktu_ambil"].isoformat(), ambang, p["catatan"])
    return _csv(f"analisis-proses-{pid}", kolom, [(*r, *asal) for r in isi])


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
        jumlah = dict(c.execute("SELECT jumlah, count(*) FROM analisis.profil_bangunan WHERE gabungan_id = %s GROUP BY 1 ORDER BY 1", (gid,)).fetchall())
        matriks = [{"kombinasi": list(k), "bangunan": n} for k, n in sorted(gabungan.matriks(c, gid).items())]
    return {**g, "per_jumlah": jumlah, "matriks": matriks, "catatan": "Profil, bukan skor risiko; per bangunan bersifat indikatif."}


def _profil(conn, gid: int) -> list[tuple]:
    return conn.execute("SELECT id_bangunan, jumlah, rincian FROM analisis.profil_bangunan WHERE gabungan_id = %s ORDER BY id_bangunan", (gid,)).fetchall()


@publik.get("/gabungan/{gid}/warna")
def warna_gabungan(gid: Id, admin_: Peran):
    """{id: jumlah periode/bahaya}"""
    with buka(admin_) as c:
        g = _gabungan(c, gid, admin_)
        if g["status"] == DIPERBARUI:
            return g
        return {"gabungan_id": gid, "status": g["status"], "objek": {r[0]: r[1] for r in _profil(c, gid)}}


@publik.get("/gabungan/{gid}/csv")
def csv_gabungan(gid: Id, admin_: Peran):
    with buka(admin_) as c:
        g = _gabungan(c, gid, admin_)
        if g["status"] == DIPERBARUI:
            return g
        isi = _profil(c, gid)
    kolom = ["id", "jumlah", "bahaya", "periode", "gabungan_id", "jenis", "status", "ambang", "proses_ids"]
    asal = (gid, g["jenis"], g["status"], g["ambang"], g["proses_ids"])
    return _csv(f"analisis-gabungan-{gid}", kolom, [(b, n, [e["bahaya"] for e in r], [e["periode"] or "" for e in r], *asal) for b, n, r in isi])


@publik.get("/bangunan/{id_bangunan}")
def profil_bangunan(id_bangunan: Annotated[str, Path(pattern=r"^BTG-BLD-\d{6}$")], admin_: Peran, ambang: Ambang = 0):
    with buka(admin_) as c:
        if not c.execute("SELECT 1 FROM core.registri_id WHERE id = %s", (id_bangunan,)).fetchone():
            raise HTTPException(404, "ID bangunan tidak dikenal.")
        dalam = f"{_PROSES} WHERE p.jenis_target = 'bangunan' AND p.luas_bahaya_m2 IS NOT NULL" + (" AND p.status <> 'diarsipkan'" if admin_ else f" AND {_TAMPAK}")
        q = (f"SELECT x.*, o.zona_keyakinan AS zona, o.persen, o.kelas FROM ({dalam}) x JOIN analisis.hasil_objek o ON o.proses_id = x.id AND o.id_target = %s "
             "WHERE o.zona_keyakinan = 'sekitar' OR o.persen >= %s::float8 - 1e-9 ORDER BY x.id")
        bahaya = [{**{k: p[k] for k in ("zona", "persen", "kelas", "lapisan", "subkategori", "periode_label", "status", "versi_hash", "waktu_ambil")},
                   "proses_id": p["id"], **_label(p)} for p in _baris(c.execute(q, (id_bangunan, ambang)))]
    return {"id": id_bangunan, "bahaya": bahaya}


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
        antrean.tambah(c, "sinkron", {})
    return {"status": "antre"}


@tulis.post("/lapisan/{lid}/cek-pembaruan", status_code=202)
def cek_pembaruan(lid: Id, body: CekIn | None = None):
    with buka() as c:
        _ada_lapisan(c, lid)
        antrean.tambah(c, "cek", {"lapisan_id": lid, **{k: v for k, v in (body or CekIn()).model_dump().items() if v}})
    return {"status": "antre"}


def _pengaturan(conn, lid: int) -> tuple:
    """Kolom yang memengaruhi angka atau label hasil."""
    return conn.execute("SELECT kategori, subkategori, sifat, berkelas, skala, periode_mulai, periode_selesai, periode_label, periode_parsial, "
                        "pemetaan_atribut, pemetaan_kelas->'kode' FROM analisis.lapisan WHERE id = %s", (lid,)).fetchone()


@tulis.patch("/lapisan/{lid}")
def ubah_lapisan(lid: Id, body: LapisanPatch):
    """Perubahan apa pun membatalkan verifikasi, kecuali diverifikasi ulang dalam permintaan yang sama.
    Bila nilainya benar-benar berubah, proses dan gabungan yang memakai lapisan ini diarsipkan."""
    ubah = body.model_dump(exclude_unset=True, exclude={"oleh", "verifikasi", "pemetaan_kelas"})
    if "pemetaan_atribut" in ubah:
        ubah["pemetaan_atribut"] = json.dumps(ubah["pemetaan_atribut"] or {})
    if "skala" in ubah:
        ubah["sumber_skala"] = "admin"
    with buka() as c:
        _ada_lapisan(c, lid)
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


@tulis.post("/proses/{pid}/verifikasi")
def verifikasi_proses(pid: Id, body: Oleh):
    with buka() as c:
        admin.verifikasi_proses(c, pid, body.oleh)
    return {"id": pid, "status": "terverifikasi"}


@tulis.post("/proses/{pid}/arsipkan")
def arsipkan_proses(pid: Id):
    with buka() as c:
        admin.arsipkan_proses(c, pid)
    return {"id": pid, "status": "diarsipkan"}


@tulis.post("/gabungan", status_code=202)
def buat_gabungan(body: GabunganIn):
    with buka() as c:
        gabungan.periksa(c, body.jenis, body.proses_ids, body.ambang)  # penolakan langsung 422; perhitungan di antrean
        antrean.tambah(c, "gabungan", body.model_dump())
    return {"status": "antre"}


@tulis.post("/gabungan/{gid}/verifikasi")
def verifikasi_gabungan(gid: Id, body: Oleh):
    with buka() as c:
        admin.verifikasi_gabungan(c, gid, body.oleh)
    return {"id": gid, "status": "terverifikasi"}


@tulis.post("/gabungan/{gid}/arsipkan")
def arsipkan_gabungan(gid: Id):
    with buka() as c:
        admin.arsipkan_gabungan(c, gid)
    return {"id": gid, "status": "diarsipkan"}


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
    app.add_exception_handler(psycopg.OperationalError, jawab(503, "Basis data analisis tidak tersedia atau permintaan melewati batas waktu."))
