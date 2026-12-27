import numpy as np
from PIL import Image

from pipeline import common as C
from pipeline import terrain as T


def test_rim_mask_covers_the_alps():
    m = C.rim_mask(450, 1100, 4)
    at = lambda la, lo: m[int((C.N - la) * 100), int((lo - C.W) * 100)]
    assert at(47.0, 11.0) and at(44.5, 6.8) and not at(45.0, 10.0) and .35 < m.mean() < .65


def test_shade_matches_slope(tmp_path):
    y, x = np.mgrid[:66, :98]
    a = T.shade((x * 30 + y * -20).astype(np.float32), 100, 100)           # 30 % nach Ost, -20 % nach Süd
    C.save_webp(tmp_path / "n.webp", a, 62)
    b = np.asarray(Image.open(tmp_path / "n.webp").convert("L")).astype(float)
    ln = np.sqrt(1 + .3 ** 2 + .2 ** 2)
    assert b.shape == (128, 96) and abs(b[:60].mean() - (127.5 - 127.5 * .3 / ln)) < 3 and abs(b[70:].mean() - (127.5 + 127.5 * .2 / ln)) < 3


def test_heights_survive_the_wave_code(tmp_path):
    h = np.linspace(-50, 4800, 128 * 64).reshape(64, 128)
    C.save_webp(tmp_path / "h.webp", C.enc_wave(h))
    assert abs(C.dec_wave(np.asarray(Image.open(tmp_path / "h.webp"))) - h).max() <= 1.01
