"""Gemessene Schneehöhen und Temperaturen aus sechs offenen Messnetzen und Prüfung der Neuschneeprognose."""
import csv
import gzip
import io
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


TIROL = os.environ.get("TIROL_URL", "https://static.avalanche.report/weather_stations/stations.geojson")
LOMBARDIA = os.environ.get("LOMBARDIA_URL", "https://www.dati.lombardia.it/resource")
FRANCE = os.environ.get("FRANCE_URL", "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/QUOT")
SUEDTIROL = os.environ.get("SUEDTIROL_URL", "https://tourism.opendatahub.com/v1/Weather/Measuringpoint")


def tirol():
    """Lawinenwarndienst Tirol und Partner."""
    out = []
    for f in get(TIROL).json()["features"]:
        p, (lo, la, *z) = f["properties"], f["geometry"]["coordinates"]
        hs, t = num(p.get("HS"), 0, 900), num(p.get("LT"), -50, 45)
        if not z or not inside(la, lo) or p.get("operator") == "GeoSphere Austria" or (hs is None and t is None):
            continue
        o = dict(id="A" + str(f["id"])[:12], name=p["name"], lat=round(la, 4), lon=round(lo, 4), alt=round(z[0]), time=iso(p["date"]).astimezone(timezone.utc).isoformat(), src="LWD Tirol")
        if hs is not None:
            o["hs"] = round(hs)
            if num(p.get("HSD24"), -300, 300) is not None and z[0] > 1000:
                o["d"] = round(p["HSD24"])
        if t is not None:
            o["t"] = t
        out.append(o)
    return out


def lombardia():
    st = {s["idsensore"]: s for s in get(LOMBARDIA + "/nf78-nj6b.json", {"tipologia": "Altezza Neve", "$limit": 500}).json() if not s.get("datastop") and inside(float(s["lat"]), float(s["lng"]))}
    since = (datetime.now(timezone.utc) - timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%S")
    q = {"$where": "idsensore in(" + ",".join(f"'{k}'" for k in st) + f") and data > '{since}' and stato = 'VA'", "$order": "data", "$limit": 20000}
    by = {}
    for m in get(LOMBARDIA + "/647i-nhxk.json", q).json():
        v = num(float(m["valore"]), -10, 900)
        if v is not None:
            by.setdefault(m["idsensore"], []).append((m["data"], max(v, 0)))
    return [dict(id="L" + k, name=st[k]["nomestazione"], lat=round(float(st[k]["lat"]), 4), lon=round(float(st[k]["lng"]), 4), alt=round(float(st[k]["quota"])),
                 time=(iso(v[-1][0]) - timedelta(hours=1)).isoformat(), src="ARPA Lombardia", hs=round(float(np.median([x for _, x in v[-3:]])))) for k, v in by.items()]


def france():
    """Météo-France, tägliche Werte je Département; meist ein bis zwei Tage alt."""
    y = datetime.now(timezone.utc).year
    oldest, new = (datetime.now(timezone.utc) - timedelta(days=4)).strftime("%Y%m%d"), {}
    for d in ("04", "05", "06", "26", "38", "73", "74"):
        raw = None
        for a in (y - 1, y):                           # der Dateiname nennt die beiden letzten Jahre
            try:
                raw = get(f"{FRANCE}/Q_{d}_latest-{a}-{a + 1}_autres-parametres.csv.gz", tries=2).content
                break
            except RuntimeError:
                continue
        if raw is None:
            print("WARNUNG Frankreich, Département", d, "fehlt")
            continue
        for q in csv.DictReader(io.StringIO(gzip.decompress(raw).decode("utf8", "replace")), delimiter=";"):
            if q["AAAAMMJJ"] < oldest:
                continue
            for k in ("NEIGETOT06", "NEIGETOTX"):
                if q[k].strip() and q["Q" + k].strip() != "2":
                    if q["AAAAMMJJ"] >= new.get(q["NUM_POSTE"], {"AAAAMMJJ": ""})["AAAAMMJJ"]:
                        new[q["NUM_POSTE"]] = {**q, "hs": float(q[k])}
                    break
    return [dict(id="F" + k, name=q["NOM_USUEL"].replace("_NIVO", "").replace("_SAPC", "").replace("-NIVOSE", "").replace(" -S-", "").strip(" _").title(), lat=round(float(q["LAT"]), 4), lon=round(float(q["LON"]), 4), alt=round(float(q["ALTI"])),
                 time=datetime.strptime(q["AAAAMMJJ"] + "06", "%Y%m%d%H").replace(tzinfo=timezone.utc).isoformat(), src="Météo-France", hs=round(q["hs"]))
            for k, q in new.items() if 0 <= q["hs"] < 900 and inside(float(q["LAT"]), float(q["LON"]))]


def suedtirol():
    j = get(SUEDTIROL, {"pagesize": 500, "pagenumber": 1}).json()
    out = []
    for p in j if isinstance(j, list) else j.get("Items", []):
        g = (p.get("GpsInfo") or [p])[0]
        la, lo, z = (g.get(k) for k in ("Latitude", "Longitude", "Altitude"))
        f = lambda k, a, b: num(float(str(p[k]).replace(",", ".")), a, b) if str(p.get(k) or "").replace(",", "").replace(".", "").replace("-", "").isdigit() else None
        hs, when = f("SnowHeight", 0, 900), p.get("LastUpdate")
        if not (la and lo and z and when) or hs is None or not inside(la, lo):
            continue
        when = datetime.fromisoformat(when[:19])
        when = (when - timedelta(hours=1)).replace(tzinfo=timezone.utc)
        out.append(dict(id="B" + str(p.get("Id")), name=p.get("Shortname") or "Südtirol", lat=round(la, 4), lon=round(lo, 4), alt=round(z), time=when.isoformat(), src="Südtirol", hs=round(hs)))
    return out


def load():
    """Alle Messnetze; fällt eines aus, bleiben die anderen. Temperaturen höchstens 6 Stunden, Schneehöhen höchstens 4 Tage alt."""
    out, now = [], datetime.now(timezone.utc)
    for f in (slf, tawes, tirol, lombardia, france, suedtirol):
        try:
            part = f()
            print(f"{f.__name__}: {len(part)} Stationen, {sum('hs' in s for s in part)} mit Schneehöhe")
        except Exception as e:
            print(f"::warning::{f.__name__} nicht verfügbar: {e!r}"[:400])
            continue
        for s in part:
            age = now - iso(s["time"])
            if age > timedelta(hours=6):
                s.pop("t", None), s.pop("d", None)
            if age > timedelta(days=4):
                s.pop("hs", None)
            if "t" in s or "hs" in s:
                out.append(s)
    if not out:
        raise RuntimeError("keine Messwerte")
    return out


def score(archive, stations, scores):
    """24-h-Neuschnee: Vorhersage gegen den gemessenen Zuwachs. Eine Vorhersage je Tag wird genau einmal bewertet."""
    keep, now = [], max((iso(s["time"]) for s in stations if "d" in s), default=None)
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
