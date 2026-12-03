"""Data uji browser analisis, HANYA di basis data salinan bernama spectra_uji (menolak berjalan di yang lain).

  SPECTRA_DB_NAME=spectra_uji backend/.venv/bin/python frontend/tests/browser/siapkan_data_uji_analisis.py <keluaran.json>

Memverifikasi lapisan dan hasil di salinan agar tampilan publik bisa diuji; verifikasi di DB dev tetap keputusan pemilik.
Perintah menyalin DB ada di README.md folder ini.
"""

import json
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(AKAR / "backend"), str(AKAR / "data-pipeline" / "db")]

from koneksi import buka_koneksi  # noqa: E402

from app.analisis import admin, gabungan, hitung, kaitan  # noqa: E402

CATATAN = "Contoh catatan uji: angka banjir belum dibandingkan dengan data BPBD."
OLEH = "uji-browser"

with buka_koneksi() as db:
    if db.execute("SELECT current_database()").fetchone()[0] != "spectra_uji":
        sys.exit("Ditolak: hanya untuk basis data spectra_uji.")

    def satu(q, *p):
        return db.execute(q, p).fetchone()[0]

    def semua(q, *p):
        return [r[0] for r in db.execute(q, p).fetchall()]

    def lapisan(pola):
        return satu("SELECT id FROM analisis.lapisan WHERE type_name LIKE %s ORDER BY id LIMIT 1", pola)

    for lid in semua("SELECT id FROM analisis.lapisan WHERE kategori = 'wilayah'"):
        admin.verifikasi_kategori(db, lid, OLEH)
    kaitan.susun_wilayah(db)

    banjir = semua("SELECT id FROM analisis.lapisan WHERE subkategori = 'banjir' AND sifat = 'kejadian' ORDER BY periode_mulai")
    karhutla = lapisan("%kebakaranhutla%")
    admin.petakan_kelas(db, karhutla, {"Rendah": "rendah", "Sedang": "sedang", "Tinggi": "tinggi"}, "uji: nilai atribut", OLEH)
    klinik, posyandu = lapisan("%klinik%"), lapisan("%posyandu%")
    for lid in (*banjir, karhutla, klinik, posyandu):
        admin.verifikasi_kategori(db, lid, OLEH)
    for lid in (klinik, posyandu):
        kaitan.kaitkan_fasilitas(db, satu("SELECT max(id) FROM analisis.versi_lapisan WHERE lapisan_id = %s AND status = 'aktif'", lid))
    db.execute("UPDATE analisis.lapisan SET catatan_publik = %s WHERE id = ANY(%s)", (CATATAN, banjir))
    db.commit()

    def proses(bahaya, target=None, verifikasi=True):
        pid = hitung.buat_proses(db, bahaya, target, oleh=OLEH)
        hitung.hitung_proses(db, pid)
        if verifikasi:
            admin.verifikasi_proses(db, pid, OLEH)
        db.commit()
        print("proses", pid, bahaya, target, flush=True)
        return pid

    pb = [proses(lid) for lid in banjir]
    pk = proses(karhutla)
    fasilitas = proses(karhutla, posyandu)
    terbaru = banjir[-3]
    draf = proses(terbaru, klinik, verifikasi=False)
    ditarik = proses(banjir[0], klinik)
    admin.arsipkan_proses(db, ditarik)

    gabung = {}
    for jenis, ids in (("deret_kejadian", pb), ("multi_bahaya", [pb[-3], pk])):
        gid = gabungan.buat(db, jenis, ids, 10)
        admin.verifikasi_gabungan(db, gid, OLEH)
        gabung[jenis] = gid
    gabung["draf"] = gabungan.buat(db, "deret_kejadian", pb[:3], 25)
    db.execute("DELETE FROM analisis.antrean")
    db.commit()

    isi = {
        "banjir": pb, "banjir_contoh": pb[-3], "karhutla": pk, "fasilitas": fasilitas, "draf": draf, "ditarik": ditarik, "gabungan": gabung, "catatan": CATATAN,
        "bangunan": satu("SELECT id_target FROM analisis.hasil_objek WHERE proses_id = %s AND zona_keyakinan = 'inti' ORDER BY persen DESC, id_target LIMIT 1", pb[-3]),
        "jumlah_warna": satu("SELECT count(*) FROM analisis.hasil_objek WHERE proses_id = %s", pk),
    }
    isi["pusat"] = db.execute("SELECT ST_X(g), ST_Y(g) FROM (SELECT ST_Transform(pusat_footprint, 4326) g FROM core.bangunan WHERE id = %s) s", (isi["bangunan"],)).fetchone()
    Path(sys.argv[1]).write_text(json.dumps(isi, indent=1))
    print(json.dumps(isi))
