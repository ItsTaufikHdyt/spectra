"""Aturan validasi analisis (dipakai API; pesan dikirim sebagai HTTP 422)."""

from __future__ import annotations


def pemetaan_kelas_sah(pemetaan: dict | None) -> bool:
    """Pemetaan kelas dianggap terkonfirmasi bila ada label kode, sumber konfirmasi, dan tanggal."""
    p = pemetaan or {}
    return bool(p.get("kode")) and bool(p.get("sumber_konfirmasi")) and bool(p.get("tanggal"))


def alasan_ditolak_sebagai_bahaya(lapisan: dict) -> str | None:
    """None bila lapisan boleh dipakai sebagai bahaya; selain itu alasan penolakan."""
    if lapisan.get("kategori") != "bahaya":
        return "Lapisan ini bukan kategori bahaya."
    if lapisan.get("status_kategori") != "terverifikasi":
        return "Kategori lapisan belum diverifikasi admin."
    if lapisan.get("status_wfs") != "terbit":
        return "Lapisan tidak tersedia di WFS geoportal."
    if lapisan.get("jenis_geometri") != "poligon" or "_pt_" in (lapisan.get("type_name") or "") or "_ln_" in (lapisan.get("type_name") or ""):
        return "Bahaya harus berupa poligon (area)."
    if lapisan.get("berkelas") and not pemetaan_kelas_sah(lapisan.get("pemetaan_kelas")):
        return "Lapisan zona berkelas: pemetaan kelas (kode ke label) belum dikonfirmasi."
    return None
