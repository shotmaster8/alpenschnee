"""Baut das Gelände: Übersicht, Detailkacheln (~62 m), Modellhöhen und Abfahrtslinien. Läuft nur einmal, danach aus dem Cache."""
import heapq
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .common import CFG, DLAT, DLON, E, N, ROOT, S, W, dump, enc_height, grid, save_png

TW, TH = 624, 448                                   # Bildpunkte je Kachel
COLS, ROWS = round((E - W) / CFG["tile_lon"]), round((N - S) / CFG["tile_lat"])
NX, NY = COLS * TW, ROWS * TH
PLON, PLAT = NX / (E - W), NY / (N - S)
BASE = os.environ.get("DEM_BASE", "/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com")


def dem_path(la, lo):
    n = f"Copernicus_DSM_COG_10_N{la:02d}_00_E{lo:03d}_00_DEM"
    return f"{BASE}/{n}/{n}.tif"


def exists(la, lo):
    p = dem_path(la, lo)
    if not p.startswith("/vsicurl/"):
        return Path(p).exists()
    import requests
    for k in range(5):
        try:
            c = requests.head(p[9:], timeout=30).status_code
            if c in (200, 403, 404):
                return c == 200
        except requests.RequestException:
            pass
        time.sleep(2 ** k)
    raise RuntimeError(f"Höhenmodell nicht erreichbar: {p}")


def read_tile(la, lo):
    """Schnittmenge einer 1°-Kachel mit der Karte, gemittelt auf die Kartenauflösung."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.windows import from_bounds
    w, e, s, n = max(lo, W), min(lo + 1, E), max(la, S), min(la + 1, N)
    x0, x1, y0, y1 = round((w - W) * PLON), round((e - W) * PLON), round((N - n) * PLAT), round((N - s) * PLAT)
    if x1 <= x0 or y1 <= y0:
        return None
    if not exists(la, lo):
        return x0, y0, np.zeros((y1 - y0, x1 - x0), np.float32)      # Meer
    for k in range(5):
        try:
            with rasterio.open(dem_path(la, lo)) as d:
                a = d.read(1, window=from_bounds(w, s, e, n, d.transform), out_shape=(y1 - y0, x1 - x0),
                           resampling=Resampling.average, boundless=False)
            return x0, y0, a.astype(np.float32)
        except rasterio.errors.RasterioError as err:
            print("neuer Versuch", la, lo, err, flush=True)
            time.sleep(3 * 2 ** k)
    raise RuntimeError(f"Kachel {la}/{lo} nicht lesbar")


def mosaic():
    H = np.zeros((NY, NX), np.float32)
    todo = [(la, lo) for la in range(int(np.floor(S)), int(np.ceil(N))) for lo in range(int(np.floor(W)), int(np.ceil(E)))]
    with ThreadPoolExecutor(6) as ex:
        for r in ex.map(lambda q: read_tile(*q), todo):
            if r:
                x, y, a = r
                H[y:y + a.shape[0], x:x + a.shape[1]] = a
    if not np.isfinite(H).all() or H.max() > 4900 or H.min() < -50:
        raise RuntimeError(f"Höhenmodell unplausibel: {H.min()} bis {H.max()} m")
    return H


def model_heights(H):
    """Mittlere Geländehöhe jeder Wetterzelle."""
    c = np.pad(H.astype(np.float64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    la, lo = grid()
    x0 = np.clip(np.round((lo - DLON / 2 - W) * PLON).astype(int), 0, NX - 1)
    x1 = np.clip(np.round((lo + DLON / 2 - W) * PLON).astype(int), x0 + 1, NX)
    y0 = np.clip(np.round((N - la - DLAT / 2) * PLAT).astype(int), 0, NY - 1)
    y1 = np.clip(np.round((N - la + DLAT / 2) * PLAT).astype(int), y0 + 1, NY)
    a = c[y1][:, x1] - c[y0][:, x1] - c[y1][:, x0] + c[y0][:, x0]
    return a / ((y1 - y0)[:, None] * (x1 - x0)[None, :])


KMX, KMY = 111.32 * np.cos(np.radians((N + S) / 2)) / PLON, 111.2 / PLAT


def snap(H, la, lo, top):
    """Startpunkt: Stelle mit passender Höhe möglichst nah an der angegebenen Lage."""
    r, c = int((N - la) * PLAT), int((lo - W) * PLON)
    ry, rx = int(2.5 / KMY), int(2.5 / KMX)
    y0, x0 = max(r - ry, 2), max(c - rx, 2)
    w = H[y0:min(r + ry, NY - 2), x0:min(c + rx, NX - 2)]
    yy, xx = np.mgrid[y0:y0 + w.shape[0], x0:x0 + w.shape[1]]
    d = np.hypot((yy - r) * KMY, (xx - c) * KMX)
    i = np.unravel_index((np.maximum(abs(w - top) - 15, 0) / 40 + d).argmin(), w.shape)
    return y0 + i[0], x0 + i[1]


def descent(H, start, base):
    """Günstigster Weg bergab bis zur Talhöhe (Dijkstra): Anstiege, Flachstücke und Felsstufen kosten."""
    m = 260
    y0, x0 = max(start[0] - m, 0), max(start[1] - m, 0)
    from scipy.ndimage import gaussian_filter
    Z = gaussian_filter(H[y0:start[0] + m, x0:start[1] + m], 1.4)
    hh, ww = Z.shape
    s = (start[0] - y0, start[1] - x0)
    Z[s] = max(Z[s], base + 1)
    dist, par, pq, end = {s: 0.0}, {}, [(0.0, s)], None
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        if Z[u] <= base:
            end = u
            break
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                v = (u[0] + dr, u[1] + dc)
                if (dr or dc) and 0 < v[0] < hh - 1 and 0 < v[1] < ww - 1:
                    L = 1000 * np.hypot(dr * KMY, dc * KMX)
                    k = (Z[u] - Z[v]) / L
                    q = d + L * (1 + 40 * max(0, -k) + 6 * max(0, k - .55) + 1.2 * max(0, .1 - k))
                    if q < dist.get(v, 1e18):
                        dist[v], par[v] = q, u
                        heapq.heappush(pq, (q, v))
    if end is None:
        return None
    p = [end]
    while p[-1] != s:
        p.append(par[p[-1]])
    p = np.array(p[::-1], float) + (y0, x0)
    q = np.pad(p, ((4, 4), (0, 0)), "edge")
    p = np.stack([np.convolve(q[:, j], np.ones(9) / 9, "valid") for j in (0, 1)], 1)
    return p[np.unique(np.linspace(0, len(p) - 1, min(len(p), 80)).astype(int))]


def resorts(H):
    out = []
    for name, land, la, lo, top, base in json.loads((ROOT / "pipeline/resorts.json").read_text()):
        if not (S + .02 < la < N - .02 and W + .02 < lo < E - .02):
            continue
        y, x = snap(H, la, lo, top)
        z = float(H[y, x])
        p = descent(H, (y, x), base)
        if abs(z - top) > 90 or p is None:
            print(f"AUSGELASSEN {name}: Höhe {z:.0f} statt {top} m, Weg {'ja' if p is not None else 'nein'}")
            continue
        km = float(np.hypot(np.diff(p[:, 0]) * KMY, np.diff(p[:, 1]) * KMX).sum())
        end = p[-1].astype(int)
        out.append(dict(name=name, land=land, top=round(z), base=round(float(H[end[0], end[1]])), km=round(km, 1),
                        path=[[round(N - (a + .5) / PLAT, 5), round(W + (b + .5) / PLON, 5)] for a, b in p]))
    print(len(out), "Skigebiete")
    return out


def main(out):
    out = Path(out)
    H = mosaic()
    f = max(1, round(NX / 2200))
    while NX % f or NY % f:
        f -= 1
    save_png(out / "over.png", enc_height(H.reshape(NY // f, f, NX // f, f).mean((1, 3))))
    P, tiles = np.pad(H, 1, "edge"), []
    for r in range(ROWS):
        for c in range(COLS):
            a = P[r * TH:(r + 1) * TH + 2, c * TW:(c + 1) * TW + 2]          # 1 Bildpunkt Rand für nahtlose Kanten
            if a.max() >= CFG["min_top"]:
                save_png(out / f"t_{r}_{c}.png", enc_height(a))
                tiles.append([r, c])
    z = model_heights(H)
    np.save(out / "oro.npy", z.astype(np.float32))
    save_png(out / "oro.png", enc_height(z))
    dump(out / "resorts.json", resorts(H))
    dump(out / "meta.json", dict(west=W, east=E, south=S, north=N, cols=COLS, rows=ROWS, tw=TW, th=TH, tiles=tiles))
    print(f"{len(tiles)} Kacheln, höchster Punkt {H.max():.0f} m")


if __name__ == "__main__":
    main(sys.argv[1])
