"""Skigebiete der Alpen ab 20 km Piste aus OpenSkiMap (OpenStreetMap, ODbL): Berg, Tal, Pistenkilometer, Hanglinien für die Skifahrer."""
import json
import os
import re
import sys
from pathlib import Path

import numpy as np

from .common import CFG, E, N, S, W, dec_height, dump

URL = os.environ.get("OPENSKI_URL", "https://tiles.openskimap.org/geojson")
LAND = {"AT", "DE", "CH", "IT", "FR", "SI", "LI", "MC"}


def in_rim(lo, la):
    p, c = CFG["rim"], False
    q = list(zip(p[::2], p[1::2]))
    for (ax, ay), (bx, by) in zip(q, q[1:] + q[:1]):
        if (by > la) != (ay > la) and lo < (ax - bx) * (la - by) / (ay - by) + bx:
            c = not c
    return c and W + .02 < lo < E - .02 and S + .02 < la < N - .02


def short(name, top=26):
    """Kurzer Name für das Schild auf der Karte."""
    n = re.split(r"\s*[,|(:;]", name)[0].strip()
    if len(n) > top and "/" in n:
        n = n.split("/")[0].strip()
    if len(n) > top:
        w = ""
        for part in re.split(r"(?<=[\s\-–])", n):
            if len(w + part) > top:
                break
            w += part
        n = (w.rstrip(" -–") or n[:top]) + " …"
    return n


def km(p):
    d = (((p.get("statistics") or {}).get("runs") or {}).get("byActivity") or {}).get("downhill") or {}
    return sum(v.get("lengthInKm") or 0 for k, v in (d.get("byDifficulty") or {}).items() if k != "freeride")


def collect(areas, lifts):
    """Führt Gebiete und Lifte zusammen. Verbünde, die nur aus kleineren Gebieten bestehen, werden zum Suchbegriff."""
    A = {}
    for f in areas:
        p = f["properties"]
        if p.get("name") and "downhill" in (p.get("activities") or []) and p.get("status") in ("operating", None):
            A[p["id"]] = dict(p=p, lifts={}, km=km(p))
    for f in lifts:
        p, c = f["properties"], f["geometry"]["coordinates"]
        if p.get("status") != "operating" or p.get("access") in ("private", "no") or f["geometry"]["type"] != "LineString" or len(c[0]) < 3 or not (W < c[0][0] < E and S < c[0][1] < N):
            continue
        for a in p.get("skiAreas") or []:
            i = a["properties"]["id"]
            if i in A:
                A[i]["lifts"][p["id"]] = (p.get("liftType"), c[0], c[-1])
    out = {}
    for i, a in A.items():
        real = [x for x in a["lifts"].values() if x[0] != "magic_carpet"]
        if not real and a["km"] < .5 or not a["lifts"]:
            continue
        ends = [e for _, u, v in (real or a["lifts"].values()) for e in (u, v)]
        t, b = max(ends, key=lambda e: e[2]), min(ends, key=lambda e: e[2])
        if in_rim(*t[:2]) and in_rim(*b[:2]) and t[2] - b[2] >= 15:
            out[i] = dict(a, t=t, b=b, group=[])
    drop = set()
    ids = {i: set(a["lifts"]) for i, a in out.items()}
    for i, mine in ids.items():
        kids = [j for j, o in ids.items() if j != i and 3 <= len(o) < .75 * len(mine) and len(o & mine) >= .9 * len(o)]
        if len(kids) >= 2 and len(set().union(*(ids[j] for j in kids)) & mine) >= .75 * len(mine):
            drop.add(i)
            for j in kids:
                out[j]["group"].append(out[i]["p"]["name"])
    r = []
    for i, a in out.items():
        if i in drop:
            continue
        pl = [q for q in a["p"].get("places") or [] if q.get("iso3166_1Alpha2") in LAND]
        en = [q["localized"]["en"] for q in pl if q.get("localized", {}).get("en")]
        find = list(dict.fromkeys(x for q in en for x in (q.get("locality"), q.get("region")) if x))[:12]
        land = list(dict.fromkeys(q["iso3166_1Alpha2"] for q in pl))
        pos = lambda e: [round(e[1], 4), round(e[0], 4), round(e[2])]
        r.append(dict(id=i[:10], name=a["p"]["name"], short=short(a["p"]["name"]), land=land, find=" ".join(find + a["group"]), km=round(a["km"], 1), lifts=len(a["lifts"]), t=pos(a["t"]), b=pos(a["b"]), **({"web": w} if (w := next((x for x in a["p"].get("websites") or [] if str(x).startswith("http")), None)) else {})))
    r.sort(key=lambda x: (-x["km"], -x["lifts"], x["name"]))
    return r, len(drop)


def heights(terrain, meta):
    """Höhenfeld aus den fertigen Kacheln."""
    from PIL import Image
    tw, th = meta["tw"], meta["th"]
    H = np.zeros((meta["rows"] * th, meta["cols"] * tw), np.float32)
    for r, c in meta["tiles"]:
        H[r * th:(r + 1) * th, c * tw:(c + 1) * tw] = dec_height(np.asarray(Image.open(terrain / "full" / f"t_{r}_{c}.png")))[1:-1, 1:-1]
    return H


def main(terrain, out):
    from .forecast import get
    from .terrain import PLAT, PLON, descent
    terrain = Path(terrain)
    load = lambda n: get(f"{URL}/{n}.geojson").json()["features"]
    r, dropped = collect(load("ski_areas"), load("lifts"))
    r = [a for a in r if a["km"] >= CFG["min_km"]]
    if len(r) < CFG.get("min_areas", 300):
        raise RuntimeError(f"nur {len(r)} Skigebiete gefunden")
    H, n = heights(terrain, json.loads((terrain / "meta.json").read_text())), 0
    for a in r:
        drop = a["t"][2] - a["b"][2]
        if a["km"] < 4 or drop < 250:                  # kleine Hügel bekommen keine Skifahrer
            continue
        s = int((N - a["t"][0]) * PLAT), int((a["t"][1] - W) * PLON)
        p = descent(H, s, float(H[s]) - min(.62 * drop, 750), 130)
        if p is not None and len(p) >= 6:
            q = p[np.unique(np.linspace(0, len(p) - 1, 12).astype(int))]
            a["path"] = [[round(N - (y + .5) / PLAT, 4), round(W + (x + .5) / PLON, 4)] for y, x in q]
            n += 1
    dump(Path(out) / "resorts.json", r)
    print(f"{len(r)} Skigebiete, {dropped} Verbünde aufgelöst, {n} mit Skifahrern. Größte:", ", ".join(f"{a['short']} {a['km']:.0f}" for a in r[:25]))


if __name__ == "__main__":
    main(*sys.argv[1:3])
