"""GET /api/elevasi?lat=&lon= : ketinggian DTM (m) dari COG data-pipeline/processed/dem/dem_cog.tif.

Dibaca dengan gdallocationinfo (GDAL CLI; venv backend tanpa rasterio), jadi nilainya identik dengan alat itu.
Di luar cakupan atau nodata -> elevasi null. Koordinat dibulatkan 6 desimal (±0,1 m) sebagai kunci cache.
"""
from __future__ import annotations

import json
import os
import subprocess
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

DEM = Path(os.environ.get("SPECTRA_DEM_DIR", Path(__file__).resolve().parents[2] / "data-pipeline" / "processed" / "dem"))
router = APIRouter()


@lru_cache(maxsize=1)
def cakupan() -> dict | None:
    p = DEM / "tiles" / "cakupan.json"
    return json.loads(p.read_text()) if p.exists() else None


@lru_cache(maxsize=4096)
def baca(lat: float, lon: float) -> float | None:
    out = subprocess.run(["gdallocationinfo", "-valonly", "-b", "1", "-wgs84", str(DEM / "dem_cog.tif"), str(lon), str(lat)],
                         capture_output=True, text=True, timeout=5, env={**os.environ, "GDAL_PAM_ENABLED": "NO"})
    v = out.stdout.strip()
    if out.returncode or not v:
        return None
    v = float(v)
    return None if v == -9999 else v


@router.get("/api/elevasi")
def elevasi(lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180)):
    c = cakupan()
    if c is None:
        raise HTTPException(503, "DEM belum diolah (data-pipeline/scripts/ortho/olah_dem.sh)")
    lat, lon = round(lat, 6), round(lon, 6)
    dalam = c["barat"] <= lon <= c["timur"] and c["selatan"] <= lat <= c["utara"]
    return {"lat": lat, "lon": lon, "elevasi": baca(lat, lon) if dalam else None, "satuan": "m",
            "jenis": c.get("jenis"), "datum_tinggi": c.get("datum_tinggi")}
