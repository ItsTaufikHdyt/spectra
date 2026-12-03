import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import elevasi
from app.main import app

pytestmark = pytest.mark.skipif(elevasi.cakupan() is None, reason="processed/dem belum ada")
klien = TestClient(app)


def test_sama_dengan_gdallocationinfo():
    c = elevasi.cakupan()
    for i in range(1, 6):
        lat = round(c["selatan"] + (c["utara"] - c["selatan"]) * i / 6, 6)
        lon = round(c["barat"] + (c["timur"] - c["barat"]) * i / 6, 6)
        r = klien.get("/api/elevasi", params={"lat": lat, "lon": lon}).json()
        v = subprocess.run(["gdallocationinfo", "-valonly", "-b", "1", "-wgs84", str(elevasi.DEM / "dem_cog.tif"), str(lon), str(lat)],
                           capture_output=True, text=True).stdout.strip()
        assert r["elevasi"] == (None if float(v) == -9999 else float(v))


def test_luar_cakupan_null():
    assert klien.get("/api/elevasi", params={"lat": 0.0, "lon": 117.0}).json()["elevasi"] is None
    assert klien.get("/api/elevasi", params={"lat": 999, "lon": 0}).status_code == 422
