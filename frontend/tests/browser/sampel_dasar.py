"""10 sampel bangunan varian _dtm (dipakai uji_lapisan_dasar.cjs): dasar bangunan (z verteks terendah, = isi tile)
dan titik-titik tapak (verteks di z dasar) dalam WGS84. Sampel deterministik: tiap ke-n bangunan.

    data-pipeline/.venv/bin/python sampel_dasar.py <api_api_dtm.city.jsonl> [n=10]
"""
import json
import sys

from pyproj import Transformer

ke4326 = Transformer.from_crs(32650, 4326, always_xy=True).transform
baris = open(sys.argv[1], encoding="utf-8").read().splitlines()
kepala, fitur = json.loads(baris[0]), baris[1:]
(sx, sy, sz), (tx, ty, tz) = kepala["transform"]["scale"], kepala["transform"]["translate"]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
keluar = []
for f in fitur[:: max(1, len(fitur) // n)][:n]:
    f = json.loads(f)
    v = [(x * sx + tx, y * sy + ty, z * sz + tz) for x, y, z in f["vertices"]]
    dasar = min(p[2] for p in v)
    tapak = sorted({(round(x, 2), round(y, 2)) for x, y, z in v if z - dasar < 0.01})
    keluar.append({"id": f["id"], "dasar": dasar, "titik": [ke4326(x, y) for x, y in tapak]})
print(json.dumps(keluar))
