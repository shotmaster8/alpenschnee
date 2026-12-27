import json

import numpy as np

from pipeline import roads as R


def way(i, pts, **t):
    return dict(type="way", id=i, tags=dict(highway="motorway", **t) if "highway" not in t else t, geometry=[dict(lat=a, lon=b) for a, b in pts])


def line(la, a, b, n=60):
    return [(la, x) for x in np.linspace(a, b, n)]


def test_twin_carriageway_and_tunnel():
    w = [way(1, line(47.0, 11.0, 11.2)), way(2, line(47.0003, 11.2, 11.0)), way(3, line(47.0, 11.2, 11.3), tunnel="yes"), way(4, line(47.0, 11.3, 11.4))]
    r = R.roads(w)
    assert abs(sum(R.length(p) for _, p in r) - .3 * R.KX) < .4
    x = np.vstack([p for _, p in r])[:, 0] / R.KX + R.W
    assert not ((x > 11.205) & (x < 11.295)).any()      # Tunnel bleibt frei


def test_loop_of_both_carriageways():
    r = R.roads([way(1, line(47.0, 11.0, 11.6)), way(2, line(47.0003, 11.0, 11.6)), way(3, [(47.0, 11.6), (47.0003, 11.6)])])
    assert abs(sum(R.length(p) for _, p in r) - .6 * R.KX) < 1.5


def test_only_long_primary_roads_and_rim():
    w = [way(1, line(47.0, 11.0, 11.9), highway="primary", ref="B 1"), way(2, line(47.2, 11.0, 11.2), highway="primary", ref="B 2"), way(3, line(45.0, 9.0, 11.0))]
    r = R.roads(w)
    assert {c for c, _ in r} == {2} and 60 < sum(R.length(p) for _, p in r) < 72


def test_chain_order_and_thin():
    c = R.chains([np.array([[1., 0], [2, 0]]), np.array([[1., 0], [0, 0]]), np.array([[2., 0], [3, 0]])])
    assert len(c) == 1 and R.length(c[0]) == 3
    t = np.linspace(0, 6, 400)
    p = np.c_[t, np.sin(t)]
    q = R.thin(p)
    assert len(q) < 60 and abs(np.interp(t, q[:, 0], q[:, 1]) - p[:, 1]).max() < .03


def test_towns():
    n = lambda name, la, lo, pop, **k: dict(lat=la, lon=lo, tags={"name": name, "population": pop, **k})
    r = R.towns([n("Innsbruck", 47.27, 11.39, "132 493"), n("Bolzano - Bozen", 46.5, 11.35, "107.000", **{"name:de": "Bozen"}), n("Dorf", 47, 11, "900"), n("München", 48.1, 11.6, "1500000"), n("Aosta / Aoste", 45.73, 7.32, "33000;2020")])
    assert [x[0] for x in r] == ["Innsbruck", "Bozen", "Aosta"] and r[1][3] == 107000


def test_file_round_trip(tmp_path, monkeypatch):
    f = [dict(type="Feature", id="w1", properties=dict(highway="motorway"), geometry=dict(type="LineString", coordinates=[[b, a] for a, b in line(47.0, 11.0, 11.9)])),
         dict(type="Feature", id="n1", properties=dict(place="city", name="Innsbruck", population="130000"), geometry=dict(type="Point", coordinates=[11.39, 47.27]))]
    (tmp_path / "x").write_text("".join("\x1e" + json.dumps(x) + "\n" for x in f))
    monkeypatch.setitem(R.CFG, "min_motorway", 10)
    monkeypatch.setitem(R.CFG, "min_towns", 1)
    R.main(tmp_path / "x", tmp_path)
    j = json.loads((tmp_path / "roads.json").read_text())
    q = np.vstack([np.cumsum(np.array(v).reshape(-1, 2), 0) for _, *v in j["lines"]]) / 1e4
    assert {x[0] for x in j["lines"]} == {1} and np.allclose(q[:, 0], 47, atol=2e-4) and np.allclose([q[:, 1].min(), q[:, 1].max()], [11, 11.9], atol=2e-3)
