"""Holt das volle 1-km-Gitter von GeoSphere Austria und rechnet daraus die Bilder für die Karte."""
import itertools
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import requests

from . import correct, depth, nowcast, snow
from .common import CM_MAX, DLAT, DLON, MM_MAX, dump, enc_sqrt, grid, rim_mask, save_webp

API = os.environ.get("GEOSPHERE_URL", "https://dataset.api.hub.geosphere.at/v1")
SET = "nwp-v2-1h-1km"
PARS = ["tp", "rain", "2t", "2r"]
LIMIT = 9_500_000                                   # die API erlaubt 10 Mio. Werte je NetCDF-Anfrage


DOWN = set()                                        # Server, die in diesem Lauf nicht antworten


def get(url, params=None, tries=6):
    err, host, lost = None, urlparse(url).netloc, 0
    if host in DOWN:
        raise RuntimeError(f"{host} antwortet nicht")
    for k in range(tries):
        wait = 5 * 2 ** k
        try:
            r = requests.get(url, params=params, timeout=(15, 150), headers={"User-Agent": "alpenschnee (GitHub Actions)"})
            if r.status_code == 200:
                return r
            err = f"HTTP {r.status_code}: {r.text[:300]}"
            if r.status_code == 429:
                wait = min(float(r.headers.get("ratelimit-reset", wait)) + 1, 240)
            elif 400 <= r.status_code < 500:
                break
        except requests.RequestException as e:
            err, lost = repr(e), lost + 1
            if lost == 2:                              # nicht weiter warten, auch nicht bei der nächsten Anfrage
                DOWN.add(host)
                break
        if k < tries - 1:
            print("warte", wait, "s:", err, file=sys.stderr, flush=True)  # stdout gehört GitHub Actions
            time.sleep(wait)
    raise RuntimeError(f"{url}: {err}")


def iso(s):
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def latest():
    """Neuester Modelllauf und seine Stunden, über eine winzige Anfrage."""
    la, lo = grid()
    j = get(f"{API}/timeseries/forecast/{SET}", {"parameters": "tp", "lat_lon": f"{la[len(la) // 2]:.3f},{lo[len(lo) // 2]:.3f}",
                                                 "output_format": "geojson"}).json()
    return iso(j["reference_time"]), [iso(t) for t in j["timestamps"]]


def open_nc(raw):
    import xarray as xr
    with tempfile.NamedTemporaryFile(suffix=".nc") as f:
        f.write(raw)
        f.flush()
        with xr.open_dataset(f.name) as d:
            return d.load()


def read_nc(raw, la, lo, nt):
    """NetCDF auf unser Gitter bringen, egal in welcher Achsenreihenfolge es kommt."""
    d = open_nc(raw)
    find = lambda *n: next(k for k in [*d.coords, *d.variables] if str(k).lower() in n)
    y, x = d[find("lat", "latitude", "y")].values, d[find("lon", "longitude", "x")].values
    if y.ndim == 2:
        y, x = y[:, 0], x[0]
    iy = np.array([abs(y - v).argmin() for v in la])
    ix = np.array([abs(x - v).argmin() for v in lo])
    if abs(y[iy] - la).max() > DLAT / 2 or abs(x[ix] - lo).max() > DLON / 2:
        raise RuntimeError("Das Gitter der Prognose passt nicht zur Karte")
    out = {}
    for p in PARS:
        v = d[p]
        dims = [k for k in v.dims if v.sizes[k] > 1 or str(k).lower() in ("time", "lat", "latitude", "y", "lon", "longitude", "x")]
        v = v.squeeze([k for k in v.dims if k not in dims])
        tm = next((k for k in v.dims if "time" in str(k).lower()), None)
        rest = [k for k in v.dims if k != tm]
        ky = next(k for k in rest if str(k).lower() in ("lat", "latitude", "y"))
        kx = next(k for k in rest if k != ky)
        a = (v.transpose(tm, ky, kx).values if tm else v.transpose(ky, kx).values[None]).astype(np.float32)
        if a.shape[0] != nt:
            raise RuntimeError(f"{p}: {a.shape[0]} statt {nt} Stunden")
        out[p] = a[:, iy][:, :, ix]
    return out


def fill(a, name):
    bad = ~np.isfinite(a)
    if bad.mean() > .02:
        raise RuntimeError(f"{name}: {bad.mean():.0%} fehlende Werte")
    return np.where(bad, np.nanmean(a), a)


def download(times):
    """Lädt Stunden in möglichst wenigen Anfragen, liefert (Stunde, Werte)."""
    la, lo = grid()
    f = lambda t: t.strftime("%Y-%m-%dT%H:%M")
    step, i = max(1, LIMIT // (len(la) * len(lo) * len(PARS))), 0
    while i < len(times):
        part = [q for n, q in enumerate(times[i:i + step]) if q == times[i] + timedelta(hours=n)]
        q = get(f"{API}/grid/forecast/{SET}", {"parameters": ",".join(PARS), "output_format": "netcdf", "start": f(part[0]), "end": f(part[-1]),
                "bbox": f"{la[-1] - DLAT / 4:.4f},{lo[0] - DLON / 4:.4f},{la[0] + DLAT / 4:.4f},{lo[-1] + DLON / 4:.4f}"})
        d = read_nc(q.content, la, lo, len(part))
        for k, t in enumerate(part):
            yield t, np.stack([fill(d[p][k], p) for p in PARS])
        i += len(part)
        time.sleep(.5)


def fetch(times, run=None, cache=None):
    """Liefert je Stunde (tp, rain, 2t, 2r). Mit cache wird jede Stunde eines Laufs nur einmal geladen."""
    if not cache:
        return (tuple(a) for _, a in download(times))
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    name = {t: cache / f"{run:%Y%m%d%H}_{t:%Y%m%d%H}.npy" for t in times}
    todo, new = [t for t in times if not name[t].exists()], []
    print(f"{len(times)} h, davon {len(todo)} neu laden", flush=True)
    try:
        for t, a in download(todo):
            new.append(name[t])
            np.save(name[t], a.astype(np.float16))
    except Exception:
        for q in new:                                  # halbe Läufe nicht behalten
            q.unlink(missing_ok=True)
        raise
    for old in set(cache.glob("*.npy")) - set(name.values()):
        old.unlink()                                   # anderer Lauf oder vergangene Stunde
    return (tuple(np.load(name[t]).astype(np.float32)) for t in times)


def saved(cache, now=None):
    """Zuletzt geladener Lauf ab der laufenden Stunde, falls der Wetterserver ausfällt."""
    now = (now or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    p = lambda q: datetime.strptime(q, "%Y%m%d%H").replace(tzinfo=timezone.utc)
    have = sorted(tuple(p(k) for k in q.stem.split("_")) for q in Path(cache).glob("[0-9]*_[0-9]*.npy"))
    run = have[-1][0] if have else None
    times = [t for r, t in have if r == run and t >= now]
    if len(times) < 6 or times != [now + timedelta(hours=k) for k in range(len(times))]:
        raise RuntimeError("Kein brauchbarer Modelllauf im Zwischenspeicher")
    return run, times


class Sampler:
    """Bilinear auf dem Wettergitter, genau wie Shader und Seite."""

    def __init__(self, lats, lons):
        la, lo = grid()
        x = np.clip((np.asarray(lons) - lo[0]) / DLON, 0, len(lo) - 1.001)
        y = np.clip((la[0] - np.asarray(lats)) / DLAT, 0, len(la) - 1.001)
        self.i, self.j = x.astype(int), y.astype(int)
        self.a, self.b = x - self.i, y - self.j

    def __call__(self, v):
        i, j, a, b = self.i, self.j, self.a, self.b
        return (v[..., j, i] * (1 - a) + v[..., j, i + 1] * a) * (1 - b) + (v[..., j + 1, i] * (1 - a) + v[..., j + 1, i + 1] * a) * b


def half(v):
    n, m = v.shape[-2] // 2 * 2, v.shape[-1] // 2 * 2
    v = v[..., :n, :m]
    return (v[..., ::2, ::2] + v[..., 1::2, ::2] + v[..., ::2, 1::2] + v[..., 1::2, 1::2]) / 4


def clip_rim(v):
    """Außerhalb des Alpenumrisses null: unsichtbar, spart aber die Hälfte der Dateigröße."""
    la, lo = grid()
    return np.where(rim_mask(*v.shape[:2], 6, (lo[0] - DLON / 2, lo[-1] + DLON / 2, la[-1] - DLAT / 2, la[0] + DLAT / 2))[..., None], v, 0).astype(np.uint8)


def write_frame(out, k, cm, tp, line, T):
    save_webp(out / f"s{k:02d}.webp", clip_rim(np.dstack([enc_sqrt(c, CM_MAX) for c in cm])))
    top = np.dstack([enc_sqrt(half(tp), MM_MAX), np.round(half(line) / 20).astype(np.uint8), np.zeros(half(tp).shape, np.uint8)])
    low = np.dstack([np.round((np.clip(half(t), -45, 40) + 45) * 3).astype(np.uint8) for t in T])
    save_webp(out / f"w{k:02d}.webp", np.vstack([clip_rim(top), clip_rim(low)]))


def render(out, z, hours, run, times, resorts, stations=(), nc=None):
    """hours liefert je Stunde (tp, rain, t, rh). Schreibt T+1 Bilder; Bild k gilt für Beginn + k Stunden."""
    out, la, lo = Path(out), *grid()
    if z.shape != (len(la), len(lo)):
        raise RuntimeError("Modellhöhen passen nicht zum Gitter, Gelände neu bauen")
    pts = [(r[k][:2], r[k][2]) for r in resorts for k in ("t", "b")]
    pts += [((s["lat"], s["lon"]), s["alt"]) for s in stations]
    at = Sampler([p[0][0] for p in pts], [p[0][1] for p in pts])
    dz = np.array([p[1] for p in pts]) - at(z)
    n, src, first = 2 * len(resorts), iter(hours), []
    lin = lambda v: v[1] + np.where(dz < 0, v[0] - v[1], v[2] - v[1]) * np.clip(abs(dz) / 500, 0, 2)
    res = []                                           # Messung minus Prognose zur selben Zeit
    for k in range(min(2, len(times))):
        first.append(next(src))
        tp, rain, t, rh = first[-1]
        T = lin(at(snow.hour_fields(t, rh, np.maximum(tp, 0), np.clip(rain, 0, None), z)[0]))
        for i, s in enumerate(stations):
            if s.get("t") is not None and -1800 <= (iso(s["time"]) - times[k]).total_seconds() < 1800:
                res.append((s["lat"], s["lon"], s["alt"], s["t"] - T[n + i]))
    fix, check = correct.build(res)
    print("Temperatur gegen Messungen:", check, flush=True)
    dT = np.stack([fix(z + d) for d in snow.LEVELS]) if fix else 0.0
    pack, rows = snow.Pack((3, *z.shape)), []
    for k, (tp, rain, t, rh) in enumerate(itertools.chain(first, src)):
        if not (-60 < t.min() and t.max() < 50 and tp.min() > -.5 and tp.max() < 200):
            raise RuntimeError(f"Unplausible Prognosewerte in Stunde {k}")
        tp, rain = np.maximum(tp, 0), np.clip(rain, 0, None)
        T, lg, f = snow.hour_fields(t, rh, tp, rain, z, dT=dT * np.exp(-k / correct.FADE))
        line = snow.snowline(lg, z)
        tp = np.maximum(nowcast.merge(tp, times[k], nc), 0)   # der Schneeanteil bleibt, die Menge kommt aus der Kurzfristprognose
        if k == 0:
            write_frame(out, 0, pack.cm, tp, line, T)
        cm = pack.step(T, tp * f)
        write_frame(out, k + 1, cm, tp, line, T)
        rows.append((snow.at_height(at(cm), dz), at(tp), 1 / (1 + np.exp(-lin(at(lg)))), lin(at(T))))
    if len(rows) != len(times):
        raise RuntimeError(f"{len(rows)} statt {len(times)} Stunden")
    q = np.array(rows)                                # Stunde, Größe, Punkt
    ser = lambda n: dict(c=[0] + q[:, 0, n].round(1).tolist(), p=q[:, 1, n].round(1).tolist(), f=q[:, 2, n].round(1).tolist(), t=q[:, 3, n].round().astype(int).tolist())
    lay = depth.Depth(stations)
    print("Schneehöhe an ausgelassenen Stationen:", lay.error)
    if lay.ok:                                         # gemessene Schneehöhe, auf das Gelände übertragen
        f, trust = lay.field(z, snow.LEVELS)
        save_webp(out / "depth.webp", np.vstack([clip_rim(np.dstack([enc_sqrt(half(v), CM_MAX) for v in f])), clip_rim(np.repeat(np.round(half(trust) * 255).astype(np.uint8)[..., None], 3, 2))]))
    known = lay.points(np.array([p[0][0] for p in pts[:n]]), np.array([p[0][1] for p in pts[:n]]), np.array([p[1] for p in pts[:n]], float))
    dump(out / "resorts.json", [{**r, "s": [ser(2 * i), ser(2 * i + 1)], "d": [known[2 * i][0], known[2 * i + 1][0]], "near": known[2 * i][1]} for i, r in enumerate(resorts) if not lay.ok or known[2 * i][0] is not None])
    dump(out / "pred.json", dict(run=run.isoformat(), start=times[0].isoformat(), st={s["id"]: ser(n + i)["c"] for i, s in enumerate(stations)}))
    hl, hx = half(np.zeros(z.shape)).shape
    dump(out / "status.json", dict(
        run=run.isoformat(), start=(times[0] - timedelta(hours=1)).isoformat(), hours=len(times), made=datetime.now(timezone.utc).isoformat(timespec="minutes"),
        cm=CM_MAX, mm=MM_MAX, depth=lay.ok, dcheck=lay.error, check=check, now=nc[0].isoformat() if nc else None, g=[lo[0], la[0], DLON, DLAT, len(lo), len(la)], h=[lo[0] + DLON / 2, la[0] - DLAT / 2, DLON * 2, DLAT * 2, hx, hl]))
    return q


def main(terrain, areas, model, out, live):
    import json

    from . import stations
    terrain = Path(terrain)
    DOWN.clear()
    try:
        run, times = latest()
        if len(times) < 6:
            raise RuntimeError("Der Modelllauf enthält zu wenige Stunden")
        hours = fetch(times, run, model)
    except Exception as e:
        run, times = saved(model)
        print(f"::warning::Wetterserver nicht erreichbar, weiter mit dem Lauf von {run:%d.%m. %H} Uhr UTC:", e)
        hours = fetch(times, run, model)
    st, nc = [], None                                  # beides verbessert die Prognose, sie läuft aber auch ohne
    try:
        st = stations.load()
    except Exception as e:
        print("::warning::Messstationen nicht verfügbar:", e)
    try:
        nc = nowcast.load()
        print("Kurzfristprognose:", nc and nc[0])
    except Exception as e:
        print("::warning::Kurzfristprognose nicht verfügbar:", repr(e))
    render(out, np.load(terrain / "oro.npy").astype(float), hours, run, times, json.loads((Path(areas) / "resorts.json").read_text()), st, nc)
    if st:
        stations.update(live, st, json.loads((Path(out) / "pred.json").read_text()))
    print("fertig:", run)


if __name__ == "__main__":
    main(*sys.argv[1:6])
