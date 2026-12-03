"""Ukur pergeseran bangunan 3D terhadap orthofoto dari tiga tangkapan layar tegak lurus (dipakai uji_lapisan_dasar.cjs).

    python ukur_geser.py ortho.png bangunan.png dasar.png <meter_per_piksel>

Topeng bangunan = |bangunan - dasar|; tepinya dikorelasikan dengan tepi orthofoto pada geseran +-5 m, hanya di 60%
tengah gambar (paralaks dinding bangunan di tepi). Keluaran JSON: dx_m (+ = bangunan di timur ortho), dy_m (+ = utara),
jarak_m, skor (puncak korelasi / median; < 1,3 = tidak meyakinkan).
"""
import json
import sys

import numpy as np
from PIL import Image, ImageFilter


def abu(p):
    return np.asarray(Image.open(p).convert("L"), dtype=np.float32)


def tepi(a):
    g = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5))
    a = np.asarray(g, dtype=np.float32)
    gx = np.zeros_like(a)
    gy = np.zeros_like(a)
    gx[:, 1:-1] = a[:, 2:] - a[:, :-2]
    gy[1:-1, :] = a[2:, :] - a[:-2, :]
    return np.hypot(gx, gy)


def main():
    fa, fb, fc, mpp = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
    ortho = abu(fa)
    topeng = (np.abs(abu(fb) - abu(fc)) > 12).astype(np.float32) * 255
    eo, em = tepi(ortho), tepi(topeng)
    h, w = eo.shape
    y0, y1, x0, x1 = int(h * 0.2), int(h * 0.8), int(w * 0.2), int(w * 0.8)
    r = max(2, int(round(5 / mpp)))
    a = em[y0:y1, x0:x1]
    a = (a - a.mean()) / (a.std() + 1e-6)
    skor = {}
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            b = eo[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
            b = (b - b.mean()) / (b.std() + 1e-6)
            skor[(dx, dy)] = float((a * b).mean())
    (dx, dy), puncak = max(skor.items(), key=lambda kv: kv[1])
    med = float(np.median(list(skor.values())))
    # tepi bangunan di (x,y) cocok dengan tepi ortho di (x+dx, y+dy): bangunan berada -dx/-dy dari ortho
    print(json.dumps({"dx_m": -dx * mpp, "dy_m": dy * mpp, "jarak_m": float(np.hypot(dx, dy) * mpp),
                      "skor": puncak / med if med > 0 else float("inf"), "piksel_bangunan": int((topeng > 0).sum())}))


if __name__ == "__main__":
    main()
