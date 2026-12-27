import numpy as np
from pipeline import correct, snow
from pipeline.common import grid

la, lo = grid()
R = np.random.default_rng(5)


def stations(err, n=150):
    a, b, z = R.uniform(la[-1], la[0], n), R.uniform(lo[0], lo[-1], n), R.uniform(500, 2800, n)
    return np.stack([a, b, z, err(a, b, z)], 1)


def test_valley_cold_pool_is_corrected_only_in_the_valley():
    f, i = correct.build(stations(lambda a, b, z: np.where(z < 1000, -4., 0) + R.normal(0, .3, len(z)), 1200))
    assert i["used"] and i["cv"] < i["mae"] * .7
    s = (len(la), len(lo))
    assert np.median(f(np.full(s, 650.))) < -2.5 and abs(np.median(f(np.full(s, 2400.)))) < .3


def test_pure_noise_is_not_used():
    assert not any(correct.build(stations(lambda a, b, z: R.normal(0, 1.5, len(z))))[1]["used"] for _ in range(5))


def test_too_few_stations():
    assert correct.build([(47, 11, 600, -4)] * 3) == (None, None)


def test_correction_turns_rain_to_snow():
    o = np.ones((3, 3))
    a = snow.hour_fields(2.5 * o, 90 * o, 1 * o, .95 * o, 700 * o)[2][1]
    b = snow.hour_fields(2.5 * o, 90 * o, 1 * o, .95 * o, 700 * o, dT=-4.)[2][1]
    assert a.max() < .1 and b.min() > .9
