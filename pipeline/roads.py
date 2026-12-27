"""Große Straßen und Talstädte aus OpenStreetMap (ODbL): Autobahnen, Schnellstraßen und lange Bundes- und Passstraßen, ohne Tunnel."""
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
import requests
from scipy.spatial import cKDTree

from .areas import in_rim
from .common import CFG, E, N, S, W, dump

URLS = os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter https://overpass.private.coffee/api/interpreter https://overpass.kumi.systems/api/interpreter").split()
KX, KY = 111.32 * np.cos(np.radians((N + S) / 2)), 111.2
LONG, TWIN = CFG.get("road_km", 45), .09             # ab dieser Länge zählt eine Bundesstraße; Abstand der Gegenfahrbahn in km


def ask(q, tries=6):
    err = None
    for k in range(tries):
        try:
            r = requests.post(URLS[k % len(URLS)], data={"data": q}, timeout=400, headers={"User-Agent": "alpenschnee (GitHub Actions)"})
            if r.status_code == 200:
                j = r.json()
                if "error" not in j.get("remark", ""):
                    return j["elements"]
                err = j["remark"][:200]
            else:
                err = f"HTTP {r.status_code}"
        except (requests.RequestException, ValueError) as e:
            err = repr(e)[:200]
        if k < tries - 1:
            print("warte:", err, file=sys.stderr, flush=True)
            time.sleep(float(os.environ.get("OVERPASS_WAIT", 20)) * (k + 1))
    raise RuntimeError(f"Overpass: {err}")


def length(p):
    return float(np.hypot(*np.diff(p, axis=0).T).sum())


def chains(ways):
    """Hängt Straßenstücke mit gemeinsamen Enden aneinander, solange der Anschluss eindeutig ist."""
    ends = {}
    for i, w in enumerate(ways):
        for e in (w[0], w[-1]):
            ends.setdefault(tuple(e), []).append(i)
    used, out = set(), []
    for i in range(len(ways)):
        if i in used:
            continue
        used.add(i)
        c = list(map(tuple, ways[i]))
        for _ in range(2):
            while True:
                j = [k for k in ends[c[-1]] if k not in used]
                if len(j) != 1:
                    break
                used.add(j[0])
                w = list(map(tuple, ways[j[0]]))
                c += (w if w[0] == c[-1] else w[::-1])[1:]
            c.reverse()
        out.append(np.array(c))
    return out


def dense(p, step=.05):
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    s = np.linspace(0, d[-1], max(2, int(np.ceil(d[-1] / step)) + 1))
    return np.c_[np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1])]


def single(lines):
    """Lässt die Gegenfahrbahn weg: Stücke, die dicht neben einer schon gezeichneten Straße laufen."""
    out, seen, part = [], [], []
    for c, p in lines:                                 # in Stücken bis 10 km, sonst bliebe eine Schleife aus beiden Fahrbahnen unerkannt
        q = dense(p)
        n = max(1, round(len(q) / 200))
        k = np.linspace(0, len(q) - 1, n + 1).astype(int)
        part += [(c, q[a:b + 1]) for a, b in zip(k, k[1:])]
    for c, q in sorted(part, key=lambda x: (x[0], -len(x[1]))):
        near = np.zeros(len(q), bool)
        for t in seen:
            near |= t.query(q, distance_upper_bound=TWIN)[0] < TWIN
        if c == 1:                                     # Wende im selben Stück: der Rückweg zählt nicht noch einmal
            for a, b in cKDTree(q).query_pairs(TWIN):
                near[max(a, b)] |= abs(a - b) > 10
        i = 0
        while i < len(q):
            j = i
            while j < len(q) and near[j] == near[i]:
                j += 1
            if not near[i] and j - i >= 6:             # ab 300 m, mit Anschluss an die Nachbarstücke
                out.append((c, q[max(i - 2, 0):j + 2]))
            i = j
        seen.append(cKDTree(q))
        if len(seen) > 40:                             # wenige große Bäume statt vieler kleiner
            seen = [cKDTree(np.vstack([t.data for t in seen]))]
    return out


def thin(p, tol=.02):
    """Douglas-Peucker."""
    keep, todo = np.zeros(len(p), bool), [(0, len(p) - 1)]
    keep[[0, -1]] = True
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d, q = p[b] - p[a], p[a + 1:b] - p[a]
        L = d @ d
        t = np.clip(q @ d / L, 0, 1) if L else np.zeros(len(q))
        e = np.hypot(*(q - t[:, None] * d).T)
        k = int(e.argmax())
        if e[k] > tol:
            keep[a + 1 + k] = True
            todo += [(a, a + 1 + k), (a + 1 + k, b)]
    return p[keep]


def roads(ways):
    big, mid = [], {}
    for w in {w["id"]: w for w in ways}.values():
        g, t = w.get("geometry") or [], w.get("tags", {})
        p = np.array([[(x["lon"] - W) * KX, (N - x["lat"]) * KY] for x in g if x]).reshape(-1, 2).round(4)
        if len(p) < 2 or t.get("tunnel", "no") not in ("no", "avalanche_protector") and length(p) > .15:
            continue
        inside = [in_rim(x["lon"], x["lat"]) for x in (g[0], g[len(g) // 2], g[-1])]
        if not any(inside):
            continue
        if t["highway"] in ("motorway", "trunk"):
            big.append(p)
        elif t.get("ref"):
            mid.setdefault(re.sub(r"\s", "", t["ref"].split(";")[0]), []).append(p)
    lines = [(1, c) for c in chains(big)]
    for v in mid.values():
        if sum(map(length, v)) >= LONG:
            lines += [(2, c) for c in chains(v)]
    out = [(c, thin(p)) for c, p in single(lines)]
    return [(c, p) for c, p in out if length(p) >= .3]


def towns(nodes):
    r = {}
    for x in nodes:
        t = x.get("tags", {})
        pop = int(re.sub(r"\D", "", re.split(r"[;,(]", t.get("population", ""))[0]) or 0)
        n = t.get("name", "")
        if " - " in n or " / " in n:                   # zweisprachige Orte: deutscher Name, sonst der erste
            n = t.get("name:de") or re.split(r" [-/] ", n)[0]
        if n and pop >= 5000 and in_rim(x["lon"], x["lat"]):
            r[n] = max(r.get(n, [0]), [pop, round(x["lat"], 4), round(x["lon"], 4)])
    return [[n, la, lo, pop] for n, (pop, la, lo) in sorted(r.items(), key=lambda q: -q[1][0])]


def main(out):
    ways, nodes = [], ask(f'[out:json][timeout:300];node["place"~"^(city|town)$"]["population"]({S},{W},{N},{E});out;')
    la, lo = np.linspace(S, N, 4), np.linspace(W, E, 5)
    for a, b in zip(la, la[1:]):
        for c, d in zip(lo, lo[1:]):
            if not any(in_rim(x, y) for x in np.linspace(c, d, 12) for y in np.linspace(a, b, 12)):
                continue
            box = f"({a:.4f},{c:.4f},{b:.4f},{d:.4f})"
            ways += ask(f'[out:json][timeout:300];(way["highway"~"^(motorway|trunk)$"]{box};way["highway"="primary"]["ref"]{box};);out tags geom;')
            time.sleep(float(os.environ.get("OVERPASS_WAIT", 20)) / 10)
    r, o = roads(ways), towns(nodes)
    km = [sum(length(p) for c, p in r if c == k) for k in (1, 2)]
    if km[0] < CFG.get("min_motorway", 1500) or len(o) < CFG.get("min_towns", 40):
        raise RuntimeError(f"zu wenig Straßen: {km}, {len(o)} Orte")
    enc = []
    for c, p in r:                                     # ganze Zahlen in 1/10000 Grad, als Schritte
        q = np.c_[(N - p[:, 1] / KY) * 1e4, (W + p[:, 0] / KX) * 1e4].round().astype(int)
        enc.append([c, *q[0].tolist(), *np.diff(q, axis=0).ravel().tolist()])
    dump(Path(out) / "roads.json", dict(lines=enc, towns=o))
    print(f"{km[0]:.0f} km Autobahn und Schnellstraße, {km[1]:.0f} km Bundesstraße, {sum(len(p) for _, p in r)} Punkte, {len(o)} Orte:", ", ".join(x[0] for x in o[:30]))


if __name__ == "__main__":
    main(sys.argv[1])
