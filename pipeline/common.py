"""Gemeinsames: Kartenausschnitt, Wettergitter, Kodierung der Bilder."""
import json
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads(Path(os.environ.get("ALPEN_CONFIG", ROOT / "config.json")).read_text())
W, E, S, N = (CFG[k] for k in ("west", "east", "south", "north"))

# Gitter des GeoSphere-Modells nwp-v2-1h-1km (Zellmitten)
LON0, LAT0, DLON, DLAT = 5.0317, 43.002, 0.0135, 0.009


def grid():
    """Zellmitten im Ausschnitt; Breite von Nord nach Süd."""
    i0, i1 = int(np.ceil((W - LON0) / DLON - 1e-6)), int(np.floor((E - LON0) / DLON + 1e-6))
    j0, j1 = int(np.ceil((S - LAT0) / DLAT - 1e-6)), int(np.floor((N - LAT0) / DLAT + 1e-6))
    return LAT0 + DLAT * np.arange(j1, j0 - 1, -1), LON0 + DLON * np.arange(i0, i1 + 1)


CM_MAX, MM_MAX = 400.0, 20.0


def enc_sqrt(v, top):
    return np.round(np.sqrt(np.clip(v, 0, top) / top) * 255).astype(np.uint8)


def dec_sqrt(b, top):
    return (np.asarray(b, float) / 255) ** 2 * top


def enc_height(h):
    """Höhe in 1/8 m, verschoben um 100 m, in zwei Bytes (R hoch, G niedrig)."""
    q = np.round((np.clip(h, -100, 8000) + 100) * 8).astype(np.uint16)
    return np.dstack([(q >> 8).astype(np.uint8), (q & 255).astype(np.uint8), np.zeros(h.shape, np.uint8)])


def dec_height(rgb):
    return (rgb[..., 0].astype(float) * 256 + rgb[..., 1]) / 8 - 100


def save_png(path, arr):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(path, compress_level=9)


def enc_wave(h, step=2.0):
    """Höhe in Schritten von step Metern. Das niedrige Byte läuft auf und ab statt zu springen, das packt viel kleiner."""
    q = np.round((np.clip(h, -100, 8000) + 100) / step).astype(np.uint16)
    hi, lo = q >> 8, q & 255
    return np.dstack([hi, np.where(hi & 1, 255 - lo, lo), np.zeros(h.shape)]).astype(np.uint8)


def dec_wave(rgb, step=2.0):
    hi, lo = rgb[..., 0].astype(int), rgb[..., 1].astype(int)
    return (hi * 256 + np.where(hi & 1, 255 - lo, lo)) * step - 100


def save_webp(path, arr, quality=None):
    """Ohne quality verlustfrei (Messwerte), sonst als Bild (Schattierung)."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(path, "WEBP", **(dict(lossless=True, quality=60, method=4, exact=True) if quality is None else dict(quality=quality, method=6)))


@lru_cache(8)
def rim_mask(h, w, grow, box=(W, E, S, N)):
    """Wahr innerhalb des Alpenumrisses plus Rand (grow in Bildpunkten); außerhalb zeigt die Karte nichts."""
    from scipy.ndimage import binary_dilation
    a, b, c, d = box
    q = CFG["rim"]
    im = Image.new("1", (w, h))
    ImageDraw.Draw(im).polygon([((x - a) / (b - a) * w, (d - y) / (d - c) * h) for x, y in zip(q[::2], q[1::2])], fill=1)
    return binary_dilation(np.asarray(im), iterations=grow)


def dump(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
