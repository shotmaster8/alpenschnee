import numpy as np
import pytest
from pipeline import common, snow


def test_wet_bulb_sea_level_matches_stull():
    for t in (-10, -3, 0, 2, 8, 15):
        for rh in (30, 60, 90):
            s = t * np.arctan(.151977 * (rh + 8.313659) ** .5) + np.arctan(t + rh) - np.arctan(rh - 1.676331) + .00391838 * rh ** 1.5 * np.arctan(.023101 * rh) - 4.686035
            assert abs(snow.wet_bulb(t, snow.dewpoint(t, rh), 0) - s) < 1.0, (t, rh)


def test_wet_bulb_limits():
    assert snow.wet_bulb(1.0, 1.0, 2000) == pytest.approx(1.0, abs=1e-6)
    a = snow.wet_bulb(4.0, snow.dewpoint(4.0, 50), np.array([0., 3000.]))
    assert a[1] < a[0] < 4          # dünnere Luft: stärkere Abkühlung


def field(shape=(60, 70)):
    r = np.random.default_rng(1)
    z = 600 + 2400 * r.random(shape)
    return z, 8 - 0.0065 * z


def test_gradient_recovers_lapse_rate_and_inversion():
    z, t = field()
    assert np.allclose(snow.gradient(t, z, 17, -6e-3, -9.8e-3, 8e-3), -0.0065, atol=2e-4)
    assert np.allclose(snow.gradient(-5 + .004 * z, z, 17, -6e-3, -9.8e-3, 8e-3), .004, atol=4e-4)
    assert np.allclose(snow.gradient(np.full_like(z, 3.), np.full_like(z, 500.), 17, -6e-3, -9.8e-3, 8e-3), -6e-3)


def test_phase_is_exact_at_model_height_and_counts_graupel():
    z, t = field()
    tp = np.full_like(z, 2.0)
    rain = np.clip((t + 1) / 3, 0.02, 0.98) * tp
    _, _, f = snow.hour_fields(t, np.full_like(z, 90.), tp, rain, z)
    assert np.allclose(f[1], 1 - rain / tp, atol=.03)
    assert (f[2] >= f[1] - 1e-9).all() and (f[0] <= f[1] + 1e-9).all()


def test_real_case_without_rain_is_all_snow():
    # GeoSphere 27.12.2026 13 UTC bei Hintertux: tp 2.414, sf 2.134, rain 0 bei -10 °C
    one = np.ones((3, 3))
    _, _, f = snow.hour_fields(-10.1 * one, 100 * one, 2.414 * one, 0 * one, 3050 * one)
    assert f[1].min() > .99


def test_settling_matches_swe2hs():
    pd, s2 = pytest.importorskip("pandas"), pytest.importorskip("swe2hs")
    days = 6
    swe = pd.Series([0, .02] + [.02] * days, index=pd.date_range("2026-01-01", periods=days + 2, freq="D").astype("datetime64[ns]"))
    ref = s2.convert_1d(swe).to_numpy()[1:] * 100
    p = snow.Pack(())
    p.swe, p.cm = np.array(20.), np.array(ref[0])
    own = [ref[0]] + [[p.step(-5., 0.) for _ in range(24)][-1] for _ in range(days)]
    assert np.allclose(own, ref, rtol=.06), (own, ref)


def test_pack_melts_and_never_negative():
    p = snow.Pack((2,))
    p.step(np.array([-3., -3.]), np.array([5., 5.]))
    for _ in range(72):
        c = p.step(np.array([4., -4.]), np.zeros(2))
    assert c[0] == 0 and 3 < c[1] < 7


def test_cold_ten_mm_is_about_ten_to_fifteen_cm():
    p = snow.Pack(())
    for _ in range(10):
        c = p.step(-6., 1.)
    assert 11 < c < 15


def test_snowline():
    z = np.full((40, 40), 1000.) + np.random.default_rng(0).random((40, 40)) * 1200
    t = 6 - .006 * z                                          # 0 °C in 1000 m
    tw = snow.wet_bulb(t, t, z)
    f = 1 / (1 + np.exp((tw - .5) / .4))
    _, g, _ = snow.hour_fields(t, np.full_like(z, 100.), np.full_like(z, 1.), 1 - f, z)
    assert abs(np.median(snow.snowline(g, z)) - 917) < 25     # 0,5 °C liegen in 917 m


def test_encoding():
    v = np.linspace(0, 400, 1000)
    assert (abs(common.dec_sqrt(common.enc_sqrt(v, 400.), 400.) - v) < .02 + v * .06).all()
    h = np.array([[-5., 0, 812.3, 4808.]])
    assert np.allclose(common.dec_height(common.enc_height(h)), h, atol=.07)
    assert np.allclose(common.dec_wave(common.enc_wave(h, 1.0), 1.0), h, atol=.51)


def test_grid_hits_known_cells():
    la, lo = common.grid()
    if common.W < 11.6 < common.E:
        assert abs(lo - 11.6737).min() < 2e-3 and abs(la - 47.061).min() < 1e-3
    assert la[0] > la[-1]
