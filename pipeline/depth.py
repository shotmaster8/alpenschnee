"""Schneehöhe im Gelände, geschätzt aus gemessenen Werten: örtlicher Höhenverlauf der Stationen im Umkreis.

Bei jedem Lauf wird jede Station probeweise aus ihren Nachbarn geschätzt; der mittlere Fehler steht auf der Seite."""
import numpy as np
from scipy.ndimage import map_coordinates

from .common import DLAT, DLON, grid

R, PRIOR, RIDGE, TOP = 17.0, 0.045, 400.0, 3000.0   # Umkreis in km, cm je m Höhe, Vorsicht in m, darüber gleichbleibend


def km2(a, b, c, e):
    return ((a - c) * 111.2) ** 2 + ((b - e) * 111.32 * np.cos(np.radians(46.5))) ** 2


class Depth:
    def __init__(self, stations):
        s = [x for x in stations if x.get("hs") is not None]
        a = np.array([[x["lat"], x["lon"], x["alt"], x["hs"]] for x in s], float).reshape(-1, 4)
        self.error = None
        if len(s) >= 30:                               # jede Station aus ihren Nachbarn schätzen: Prüfung und Ausreißer
            e = np.full(len(s), np.nan)
            for i, (la, lo, z, h) in enumerate(a):
                w = km2(la, lo, a[:, 0], a[:, 1]) < (3.5 * R) ** 2
                w[i] = False
                self.a = a[w]
                m = self.moments(np.float64(la), np.float64(lo))
                if m[0] >= .5:
                    e[i] = self.at(m, z)
            ok = ~((a[:, 3] < 5) & (a[:, 2] > 1800) & (np.nan_to_num(e) > 40))  # abgewehte oder defekte Fühler
            hi = ok & np.isfinite(e) & (a[:, 2] > 1500)
            if hi.sum() >= 20:
                self.error = dict(n=int(hi.sum()), mae=round(float(abs(e - a[:, 3])[hi].mean())))
            s = [x for x, k in zip(s, ok) if k]
        self.s = s
        self.a = np.array([[x["lat"], x["lon"], x["alt"], x["hs"]] for x in s], float).reshape(-1, 4)
        self.ok = len(s) >= 30
        if self.ok:                                    # mittlerer Verlauf aller Stationen, nur für die Ansicht ohne Messwerte
            z, h = self.a[:, 2], self.a[:, 3]
            self.zz = np.arange(0, 3001, 250.0)
            w = np.exp(-(self.zz[:, None] - z) ** 2 / (2 * 250.0 ** 2)) + 1e-9
            self.hh = np.maximum.accumulate((w * h).sum(1) / w.sum(1))

    def moments(self, la, lo):
        """Gewichtete Mittel der Stationen rund um jeden Ort: Vertrauen, Bezugshöhe, Bezugswert, Steigung."""
        q = np.zeros((5, *np.shape(la)))
        for a, b, z, h in self.a:
            w = np.exp(-km2(la, lo, a, b) / (2 * R * R))
            q += w * np.array([1, z, h, z * h, z * z]).reshape(5, *([1] * np.ndim(la)))
        W = np.maximum(q[0], 1e-9)
        mz, mh = q[1] / W, q[2] / W
        g = (q[3] / W - mz * mh + RIDGE ** 2 * PRIOR) / (np.maximum(q[4] / W - mz ** 2, 0) + RIDGE ** 2)
        return np.clip((q[0] - .35) / .5, 0, 1), mz, mh, np.clip(g, 0, .12)

    @staticmethod
    def at(m, z):
        return np.maximum(m[2] + m[3] * (np.minimum(z, TOP) - m[1]), 0)

    def field(self, z, levels):
        """Raster in halber Auflösung: Schneehöhe je Höhenstufe (überall gefüllt) und Vertrauen 0 bis 1."""
        la, lo = grid()
        k = 6
        yy, xx = np.meshgrid(la[0] - DLAT * k * np.arange(len(la) // k + 2), lo[0] + DLON * k * np.arange(len(lo) // k + 2), indexing="ij")
        m = [_up(f, k, z.shape) for f in self.moments(yy, xx)]
        c = m[0]
        return np.stack([c * self.at(m, z + d) + (1 - c) * np.interp(z + d, self.zz, self.hh) for d in levels]), c

    def points(self, la, lo, z):
        """Je Ort (Schätzung oder None, nächste passende Station oder None)"""
        if not self.ok:
            return [(None, None)] * len(la)
        m = self.moments(la, lo)
        cm, out = self.at(m, z), []
        for k in range(len(la)):
            d = np.sqrt(km2(la[k], lo[k], self.a[:, 0], self.a[:, 1]))
            dz = abs(self.a[:, 2] - z[k])
            near = np.where((d < 15) & (dz < 700))[0]
            st = None
            if len(near):
                i = near[np.argmin(d[near] + dz[near] / 60)]
                st = dict(name=self.s[i]["name"], alt=int(self.a[i, 2]), hs=int(self.a[i, 3]), km=round(float(d[i])), time=self.s[i].get("time"))
            out.append((None if m[0][k] < .5 else round(float(cm[k])), st))
        return out


def _up(f, k, shape):
    j, i = np.meshgrid(np.arange(shape[0]) / k, np.arange(shape[1]) / k, indexing="ij")
    return map_coordinates(f, [j, i], order=1, mode="nearest")
