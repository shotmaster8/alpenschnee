import numpy as np
from pipeline.common import grid
from pipeline.depth import Depth

la, lo = grid()
R = np.random.default_rng(2)


def make(n=200, noise=5):
    a, b, z = R.uniform(la[-1], la[0], n), R.uniform(lo[0], lo[len(lo) // 3], n), R.uniform(500, 2800, n)
    return [dict(name=str(i), lat=a[i], lon=b[i], alt=z[i], hs=float(max(0, .06 * (z[i] - 700) + R.normal(0, noise)))) for i in range(n)]


def test_profile_is_recovered_and_unknown_regions_stay_empty():
    d = Depth(make())
    one = lambda a, b, z: d.points(np.array([a]), np.array([b]), np.array([z], float))[0]
    cm, near = one(la[250], lo[130], 2200)
    assert abs(cm - 90) < 20 and (near is None or near["km"] < 15)
    assert one(la[250], lo[-30], 2200) == (None, None)


def test_field_shape_and_trust():
    d = Depth(make())
    z = np.full((len(la), len(lo)), 1800.)
    f, c = d.field(z, [-500, 0, 500])
    assert f.shape == (3, *z.shape) and (f[2] >= f[0]).all() and c[250, 130] > .8 and c[250, -30] == 0
    cm = d.points(la[250:251], lo[130:131], np.array([1800.]))[0][0]
    assert abs(f[1][250, 130] - cm) < 6


def test_without_stations():
    assert not Depth([]).ok and Depth([]).points([47], [11], [2000]) == [(None, None)]


def test_dead_sensor_is_dropped_and_error_reported():
    s = make()
    s[0].update(alt=2400., hs=0.)
    d = Depth(s)
    assert all(x["name"] != "0" for x in d.s) and 2 < d.error["mae"] < 15
