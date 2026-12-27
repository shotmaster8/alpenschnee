"""Kurzfristprognose von GeoSphere (alle 15 Minuten neu, 3 Stunden voraus) für Österreich und Umgebung.

Sie bestimmt den Niederschlag der ersten Stunden und geht zeitlich und am Rand weich ins Wettermodell über."""
from datetime import timedelta

import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates

from .common import E, N, S, W, grid

SET = "nowcast-v1-15min-1km"
AREA = (45.50288, 8.09813, 49.47818, 17.74227)      # Süd, West, Nord, Ost
FULL, END, LAST, EDGE = 120, 180, 0.3, 15           # volles Gewicht bis 120 min, am Ende 30 %, Rand 15 km


def regrid(d, name, la, lo):
    """NetCDF im Landesnetz (EPSG:31287) oder in Grad auf unser Gitter; außerhalb NaN."""
    v = d[name].squeeze([k for k in d[name].dims if d[name].sizes[k] == 1 and "time" not in str(k).lower()])
    tm = next(k for k in v.dims if "time" in str(k).lower())
    a, b = [k for k in v.dims if k != tm]
    yy, xx = np.meshgrid(la, lo, indexing="ij")
    axis = lambda k: np.asarray(d[k].values, float) if k in d.variables and d[k].ndim == 1 else None
    is_x = lambda k: str(k).lower() in ("x", "lon", "longitude")
    ky, kx = (b, a) if is_x(a) else (a, b)
    v = v.transpose(tm, ky, kx).values.astype(np.float32)
    y, x = axis(ky), axis(kx)
    if y is not None and x is not None and (abs(y).max() > 1000 or abs(y).max() < 90 and np.ptp(y) < 30 and str(ky).lower().startswith("lat")):
        if abs(y).max() > 1000:
            from rasterio.warp import transform
            px, py = transform("EPSG:4326", "EPSG:31287", xx.ravel(), yy.ravel())
        else:
            px, py = xx.ravel(), yy.ravel()
        i, j = [(np.asarray(p) - c[0]) / ((c[-1] - c[0]) / (len(c) - 1)) for p, c in ((px, x), (py, y))]
        f = lambda m: map_coordinates(m, [j, i], order=1, mode="constant", cval=np.nan).reshape(yy.shape)
        return np.stack([f(np.where(np.isfinite(m), m, np.nan)) for m in v])
    from scipy.spatial import cKDTree                # Lage je Zelle als zweidimensionale Felder
    g = lambda *n: next(np.asarray(d[k].transpose(ky, kx).values, float) for k in d.variables if str(k).lower() in n and d[k].ndim == 2)
    qy, qx = g("lat", "latitude"), g("lon", "longitude")
    c = np.cos(np.radians(47))
    dist, n = cKDTree(np.c_[qy.ravel(), qx.ravel() * c] * 111).query(np.c_[yy.ravel(), xx.ravel() * c] * 111)
    out = v.reshape(len(v), -1)[:, n]
    out[:, dist > 1.2] = np.nan
    return out.reshape(len(v), *yy.shape)


def load():
    """(Ausgabezeit, Zeitpunkte, mm je Viertelstunde, Randgewicht) oder None, wenn die Karte außerhalb liegt."""
    from .forecast import API, get, iso, open_nc
    s, w, n, e = max(S, AREA[0]) + .01, max(W, AREA[1]) + .01, min(N, AREA[2]) - .01, min(E, AREA[3]) - .01
    if s >= n or w >= e:
        return None
    j = get(f"{API}/timeseries/forecast/{SET}", {"parameters": "rr", "lat_lon": f"{(s + n) / 2:.3f},{(w + e) / 2:.3f}", "output_format": "geojson"}, tries=3).json()
    ref, ends = iso(j["reference_time"]), [iso(t) for t in j["timestamps"]]
    r = get(f"{API}/grid/forecast/{SET}", {"parameters": "rr", "bbox": f"{s:.4f},{w:.4f},{n:.4f},{e:.4f}", "output_format": "netcdf"}, tries=3)
    d = open_nc(r.content)
    a = regrid(d, "rr", *grid())
    if len(a) != len(ends):                          # inzwischen kam eine neue Ausgabe: Zeiten aus der Datei nehmen
        tm = next(k for k in d.variables if "time" in str(k).lower() and d[k].ndim == 1 and d[k].size == len(a))
        ends = [iso(str(t)[:19]) for t in d[tm].values]
        ref = ends[0] - timedelta(minutes=15)
    ok = np.isfinite(a).all(0)
    if ok.mean() < .02 or np.nanmax(a) > 80 or np.nanmin(a) < -.5:
        raise RuntimeError(f"Kurzfristprognose unplausibel: {ok.mean():.0%} gültig, bis {np.nanmax(a):.1f} mm")
    edge = np.ones(ok.shape) if ok.all() else np.clip(distance_transform_edt(ok) / EDGE, 0, 1)
    return ref, ends, np.nan_to_num(np.maximum(a, 0)).astype(np.float32), edge


def merge(tp, hour, nc):
    """Niederschlag der Stunde, die um `hour` endet: Viertelstunden aus der Kurzfristprognose, Rest aus dem Modell."""
    if nc is None:
        return tp
    ref, ends, rr, edge = nc
    out = np.zeros_like(tp)
    for m in (45, 30, 15, 0):
        q = hour - timedelta(minutes=m)
        lead = (q - ref).total_seconds() / 60
        if q in ends:
            w = edge * np.interp(lead, [FULL, END], [1, LAST])
            out += w * rr[ends.index(q)] + (1 - w) * tp / 4
        else:
            out += tp / 4
    return out
