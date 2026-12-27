"""Schneephysik: Temperatur und Feuchte in jeder Höhe, Schneeanteil, Dichte, Setzen, Schmelzen."""
import numpy as np
from scipy.ndimage import uniform_filter

LEVELS = np.array([-500.0, 0.0, 500.0])      # Höhen relativ zur Modellzelle
TW50, TWS = 0.5, 0.4                         # Übergang Schnee/Regen in °C Feuchtkugeltemperatur
RHO_MAX, TAU_H = 204.1, 5.923 * 24           # Setzen nach SWE2HS (Aschauer et al. 2023)
DDF_H = 3.0 / 24                             # Schmelze in mm je Stunde und Grad über null


def pressure(z):
    return 1013.25 * (1 - 2.25577e-5 * np.asarray(z, float)) ** 5.2559


def e_sat(t):
    return 6.112 * np.exp(17.62 * t / (243.12 + t))


def dewpoint(t, rh):
    x = np.log(np.clip(rh, 5, 100) / 100) + 17.62 * t / (243.12 + t)
    return 243.12 * x / (17.62 - x)


def wet_bulb(t, td, z):
    """Psychrometergleichung mit Luftdruck der Höhe z, gelöst mit Newton."""
    t = np.asarray(t, float)
    td = np.minimum(td, t)
    e, g = e_sat(td), 6.62e-4 * pressure(z)
    w = (2 * t + td) / 3
    for _ in range(5):
        es = e_sat(w)
        w = w - (es - e - g * (t - w)) / (es * 17.62 * 243.12 / (243.12 + w) ** 2 + g)
    return w


def new_density(t):
    """Neuschneedichte in kg/m³ nach Hedstrom & Pomeroy (1998)."""
    return 67.92 + 51.25 * np.exp(np.minimum(t, 1.5) / 2.59)


def gradient(v, z, size, prior, lo, hi, ridge=80.0):
    """Örtliche Höhenabhängigkeit je Meter aus den Nachbarzellen. In flachem Gelände zählt der Standardwert."""
    f = lambda a: uniform_filter(np.asarray(a, float), size, mode="nearest")
    mz, mv = f(z), f(v)
    cov, var = f(z * v) - mz * mv, np.maximum(f(np.asarray(z, float) ** 2) - mz ** 2, 0)
    return np.clip((cov + ridge ** 2 * prior) / (var + ridge ** 2), lo, hi)


def logit(p):
    return np.log(p / (1 - p))


def hour_fields(t, rh, tp, rain, z, size=17, dT=0.0):
    """Eine Stunde für alle Höhenstufen. Auf Modellhöhe gilt genau der Schneeanteil des Wettermodells."""
    td = dewpoint(t, rh)
    gt = gradient(t, z, size, -6.0e-3, -9.8e-3, 8e-3)
    gd = gradient(td, z, size, -4.5e-3, -12e-3, 8e-3)
    dz = LEVELS.reshape(-1, *([1] * np.ndim(t)))
    T, TD = t + gt * dz, td + gd * dz
    tw = wet_bulb(T, TD, np.clip(z + dz, 0, 5000))
    own = -(tw - TW50) / TWS                                   # Schneeanteil nur aus der Physik (Logit)
    ref = own[1]                                               # so sieht es das Wettermodell
    if np.any(dT):                                             # Messwerte verschieben Temperatur und Taupunkt gemeinsam
        T, TD = T + dT, TD + dT
        own = -(wet_bulb(T, TD, np.clip(z + dz, 0, 5000)) - TW50) / TWS
    solid = np.clip(tp - rain, 0, None)                        # inkl. Graupel, der im Parameter sf fehlt
    fm = np.clip(np.where(tp > 0.01, solid / np.maximum(tp, 0.01), 0.5), 0.005, 0.995)
    trust = np.clip((tp - 0.01) / 0.09, 0, 1)                  # sehr wenig Niederschlag: eigene Physik
    # Ist die Modellzelle klar im Schnee oder klar im Regen, sagt ihr Anteil nicht, wie weit die Grenze weg ist
    lm = logit(fm)
    lm = np.where(fm > 0.97, np.maximum(lm, ref), np.where(fm < 0.03, np.minimum(lm, ref), lm))
    base = trust * lm + (1 - trust) * np.clip(ref, -5, 5)
    lg = np.clip(base + own - ref, -30, 30)
    return T, lg, 1 / (1 + np.exp(-lg))


class Pack:
    """Neuschneedecke seit Beginn: Zuwachs, Setzen, Schmelzen."""

    def __init__(self, shape):
        self.swe, self.cm = np.zeros(shape), np.zeros(shape)

    def step(self, t, snow, hours=1.0):
        rho = np.where(self.cm > 1e-6, self.swe / np.maximum(self.cm, 1e-6) * 100, RHO_MAX)
        rho = np.maximum(rho, RHO_MAX - (RHO_MAX - rho) * np.exp(-hours / TAU_H))
        swe = np.maximum(self.swe - DDF_H * hours * np.maximum(t, 0), 0)
        self.cm = swe / rho * 100 + snow / new_density(t) * 100
        self.swe = swe + snow
        return self.cm


def snowline(lg, z):
    """Höhe, in der die Hälfte als Schnee fällt; aus den drei Stufen, sonst fortgesetzt."""
    slope = np.maximum((lg[2] - lg[0]) / (LEVELS[2] - LEVELS[0]), 1.5e-3)
    return np.clip(z - lg[1] / slope, 0, 5000)


def at_height(levels, dz):
    """Wert zwischen den Stufen, wie im Shader: stückweise linear, begrenzt fortgesetzt."""
    k = np.clip(np.asarray(dz, float) / 500, -2, 2)
    return np.maximum(np.where(k < 0, levels[1] + (levels[0] - levels[1]) * -k, levels[1] + (levels[2] - levels[1]) * k), 0)
