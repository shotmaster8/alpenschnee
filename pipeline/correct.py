"""Korrektur der Temperatur mit aktuellen Messwerten, etwa bei Kaltluft im Tal, die das Wettermodell verpasst."""
import numpy as np
from scipy.ndimage import map_coordinates

from .common import DLAT, DLON, grid

RH, RZ, W0, FADE = 22.0, 280.0, 0.6, 9.0           # Reichweite in km und m, Vorsicht, Abklingzeit in Stunden


def spread(la, lo, z, s, skip_self=False):
    """Gewichtetes Mittel der Fehler benachbarter Stationen; weit weg oder in anderer Höhe geht es gegen null."""
    num, den = np.zeros(np.shape(z)), np.full(np.shape(z), W0)
    for i, (a, b, h, r) in enumerate(s):
        d2 = ((la - a) * 111.2) ** 2 + ((lo - b) * 111.32 * np.cos(np.radians(a))) ** 2
        w = np.exp(-d2 / (2 * RH ** 2) - (z - h) ** 2 / (2 * RZ ** 2))
        if skip_self:
            w[i] = 0
        num += w * r
        den += w
    return num / den


def build(s):
    """s: Zeilen (Breite, Länge, Höhe, Messung minus Modell). Gibt Korrekturfunktion und Prüfwerte zurück."""
    s = np.array(s, float).reshape(-1, 4)
    s = s[abs(s[:, 3]) < 15] if len(s) else s
    if len(s) < 10:
        return None, None
    before, after = abs(s[:, 3]).mean(), abs(s[:, 3] - spread(s[:, 0], s[:, 1], s[:, 2], s, True)).mean()
    info = dict(n=len(s), mae=round(float(before), 1), bias=round(float(-s[:, 3].mean()), 1), cv=round(float(after), 1), used=bool(after < before * .97))
    if not info["used"]:
        return None, info
    la, lo = grid()
    k = 8                                               # grob rechnen, dann glatt auf das Gitter bringen
    ga, go, gz = la[0] - DLAT * k * np.arange(len(la) // k + 2), lo[0] + DLON * k * np.arange(len(lo) // k + 2), np.arange(-250, 5250, 140.0)
    Z, A, O = np.meshgrid(gz, ga, go, indexing="ij")
    G = spread(A, O, Z, s)
    jj, ii = np.meshgrid(np.arange(len(la)) / k, np.arange(len(lo)) / k, indexing="ij")
    return (lambda z: map_coordinates(G, [(np.clip(z, -250, 5000) + 250) / 140, jj, ii], order=1, mode="nearest")), info
