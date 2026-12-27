"""Gemessene Schneehöhen und Temperaturen (SLF Schweiz, GeoSphere Österreich) und Prüfung der Neuschneeprognose."""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .common import E, N, S, W, dump
from .forecast import API, get, iso

SLF = os.environ.get("SLF_URL", "https://measurement-api.slf.ch/public/api/imis")
num = lambda v, lo, hi: float(v) if isinstance(v, (int, float)) and lo <= v <= hi else None
inside = lambda la, lo: S < la < N and W < lo < E


def slf():
    st = {s["code"]: s for s in get(f"{SLF}/stations").json()}
    by = {}
    for m in get(f"{SLF}/measurements").json():
        by.setdefault(m["station_code"], []).append((iso(m["measure_date"]), num(m.get("HS"), 0, 900), num(m.get("TA_30MIN_MEAN"), -50, 40)))
    out = []
    for c, rows in by.items():
        s = st.get(c)
        if not s or not inside(s["lat"], s["lon"]):
            continue
        rows.sort()
        t1 = rows[-1][0]
        hs = [(t, h) for t, h, _ in rows if h is not None]
        o = dict(id="S" + c, name=s.get("label") or s.get("name") or c, lat=round(s["lat"], 4), lon=round(s["lon"], 4), alt=round(s["elevation"]), time=t1.isoformat(), src="SLF")
        if rows[-1][2] is not None:
            o["t"] = rows[-1][2]
        if hs and t1 - hs[-1][0] <= timedelta(hours=3):
            o["hs"] = round(hs[-1][1])
            if hs[-1][0] - hs[0][0] >= timedelta(hours=22):   # Median der Randwerte gegen Messrauschen
                o["d"] = round(float(np.median([h for _, h in hs[-3:]]) - np.median([h for _, h in hs[:3]])))
        if "hs" in o or "t" in o:
            out.append(o)
    return out


def tawes():
    u = f"{API}/station/current/tawes-v1-10min"
    st = [s for s in get(u + "/metadata").json()["stations"] if s.get("is_active") and inside(s["lat"], s["lon"])]
    out = []
    for k in range(0, len(st), 60):
        part = {str(s["id"]): s for s in st[k:k + 60]}
        j = get(u, {"parameters": "TL,SCHNEE", "station_ids": ",".join(part), "output_format": "geojson"}).json()
        for f in j["features"]:
            p = f["properties"]
            s, v = part.get(str(p["station"])), {n: (q["data"] or [None])[-1] for n, q in p["parameters"].items()}
            t, hs = num(v.get("TL"), -50, 45), num(v.get("SCHNEE"), 0, 900)
            if s and (t is not None or hs is not None):
                o = dict(id="T" + str(s["id"]), name=s["name"].title(), lat=round(s["lat"], 4), lon=round(s["lon"], 4), alt=round(s["altitude"]), time=iso(j["timestamps"][-1]).isoformat(), src="GeoSphere")
                if t is not None:
                    o["t"] = t
                if hs is not None:
                    o["hs"] = round(hs)
                out.append(o)
    return out


def load():
    """Beide Netze; fällt eines aus, bleibt das andere."""
    out, errs, cut = [], [], datetime.now(timezone.utc) - timedelta(hours=6)
    for f in (slf, tawes):
        try:
            out += [s for s in f() if iso(s["time"]) > cut]
        except Exception as e:
            errs.append(f"{f.__name__}: {e!r}")
    for e in errs:
        print("WARNUNG", e)
    if not out:
        raise RuntimeError("keine Messwerte: " + "; ".join(errs))
    return out


def score(archive, stations, scores):
    """24-h-Neuschnee: Vorhersage gegen den gemessenen Zuwachs. Eine Vorhersage je Tag wird genau einmal bewertet."""
    keep, now = [], max(iso(s["time"]) for s in stations if s["src"] == "SLF") if any(s["src"] == "SLF" for s in stations) else None
    for p in archive:
        t0 = iso(p["start"]) - timedelta(hours=1)
        age = (now - t0).total_seconds() / 3600 if now else 0
        if age > 25:
            continue                                   # verpasst
        if age < 23.5:
            keep.append(p)
            continue
        pairs = [(p["st"][s["id"]][24], max(s["d"], 0)) for s in stations if "d" in s and len(p["st"].get(s["id"], [])) > 24]
        if len(pairs) >= 10:
            f, o = np.array(pairs, float).T
            scores.append(dict(day=now.date().isoformat(), start=p["start"], n=len(pairs), mae=round(float(abs(f - o).mean()), 1), bias=round(float((f - o).mean()), 1), obs=round(float(o.mean()), 1)))
    return keep, scores[-60:]


def update(live, st, pred):
    """Schreibt die Messwerte für die Karte und führt die Prüfung der Neuschneeprognose fort."""
    live = Path(live)
    old = lambda n: json.loads((live / n).read_text()) if (live / n).exists() else []
    arch, sc = old("archive.json"), old("scores.json")
    if pred["st"] and all(q["start"][:10] != pred["start"][:10] for q in arch) and all(q["start"] != pred["start"] for q in sc):
        arch.append(pred)                              # eine Vorhersage je Tag aufheben
    arch, sc = score(arch, st, sc)
    dump(live / "archive.json", arch)
    dump(live / "scores.json", sc)
    dump(live / "stations.json", dict(made=datetime.now(timezone.utc).isoformat(timespec="minutes"), list=st, scores=sc[-14:]))
    print(len(st), "Stationen,", sum("hs" in s for s in st), "mit Schneehöhe")
