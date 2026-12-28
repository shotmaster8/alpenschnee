"""Ganzer Ablauf gegen einen nachgebauten Server mit den Formaten von GeoSphere und SLF."""
import gzip
import json
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import numpy as np
import pytest
import xarray as xr
from PIL import Image

from pipeline import common, correct, forecast, nowcast, snow, stations

NOW = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
TIMES = [NOW + timedelta(hours=k) for k in range(30)]
LA, LO = common.grid()
SUB = (slice(0, 40), slice(0, 50))


def truth(k, la, lo):
    z = 1500 + 900 * np.sin(la * 60) * np.cos(lo * 45)
    t = 4 - .1 * k - .006 * (z - 1000)
    tp = np.where(k < 20, 1.5, 0.) * np.ones_like(z)
    return z, t, tp


class Mock(BaseHTTPRequestHandler):
    more, calls, flaky, asc, order = False, [], 1, True, ("time", "lat", "lon")

    def log_message(self, *a):
        pass

    def send(self, b, code=200):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(b if isinstance(b, bytes) else json.dumps(b).encode())

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        Mock.calls.append((u.path, q))
        f = lambda t: t.strftime("%Y-%m-%dT%H:%M+00:00")
        if nowcast.SET in u.path:
            q15 = [NOW + timedelta(minutes=15 * k) for k in range(1, 13)]
            if u.path.startswith("/timeseries"):
                return self.send(dict(reference_time=f(NOW), timestamps=[f(t) for t in q15], features=[]))
            from rasterio.warp import transform
            x, y = transform("EPSG:4326", "EPSG:31287", [float(LO[0]), float(LO[70])], [float(LA[60]), float(LA[0])])
            xs, ys = np.arange(x[0] - 30000, x[1] + 30000, 1000.), np.arange(y[0] - 30000, y[1] + 30000, 1000.)
            a = np.broadcast_to(1 + (ys[None, :, None] - ys[0]) / 1e5, (12, len(ys), len(xs))).astype("f4")
            ds = xr.Dataset(dict(rr=(("time", "y", "x"), a)), coords=dict(time=[t.replace(tzinfo=None) for t in q15], y=ys, x=xs))
            with tempfile.NamedTemporaryFile(suffix=".nc") as h:
                ds.to_netcdf(h.name)
                return self.send(open(h.name, "rb").read())
        if u.path.startswith("/timeseries"):
            return self.send(dict(reference_time=f(NOW - timedelta(hours=6)), timestamps=[f(t) for t in TIMES], features=[]))
        if u.path.startswith("/grid"):
            if Mock.flaky:
                Mock.flaky -= 1
                return self.send(b"busy", 503)
            s, w, n, e = map(float, q["bbox"].split(","))
            la, lo = LA[(LA >= s) & (LA <= n)], LO[(LO >= w) & (LO <= e)]
            if Mock.asc:
                la = la[::-1]
            p = lambda x: datetime.fromisoformat(x).replace(tzinfo=timezone.utc)
            ts = [t for t in TIMES if p(q["start"]) <= t <= p(q["end"])]
            assert len(la) * len(lo) * len(ts) * 4 <= 10_000_000
            yy, xx = np.meshgrid(la, lo, indexing="ij")
            d = {k: [] for k in forecast.PARS}
            for t in ts:
                k = TIMES.index(t)
                _, tt, tp = truth(k, yy, xx)
                d["2t"].append(tt), d["2r"].append(np.full_like(tt, 95)), d["tp"].append(tp), d["rain"].append(np.where(tt > 1, tp, 0))
            ds = xr.Dataset({k: (("time", "lat", "lon"), np.array(v, "f4")) for k, v in d.items()}, coords=dict(time=[t.replace(tzinfo=None) for t in ts], lat=la, lon=lo)).transpose(*Mock.order)
            with tempfile.NamedTemporaryFile(suffix=".nc") as h:
                ds.to_netcdf(h.name)
                return self.send(open(h.name, "rb").read())
        if u.path == "/slf/stations":
            return self.send([dict(code=f"X{i}", label=f"Ort {i}", lat=float(LA[5 + i]), lon=float(LO[5 + i]), elevation=2000. + i, type="SNOW_FLAT") for i in range(15)])
        if u.path == "/slf/measurements":
            r = [dict(station_code=f"X{i}", measure_date=(NOW - timedelta(minutes=30 * j)).strftime("%Y-%m-%dT%H:%M:%SZ"), HS=100 - (j > 24) * 12 + .3, TA_30MIN_MEAN=-3.) for i in range(14) for j in range(48)]
            return self.send(r + [dict(station_code="X14", measure_date=NOW.isoformat(), HS=None, TA_30MIN_MEAN=-2.)])
        if u.path.endswith("/metadata"):
            return self.send(dict(stations=[dict(id=11320, name="INNSBRUCK", lat=float(LA[9]), lon=float(LO[9]), altitude=578., is_active=True), dict(id=1, name="FERN", lat=60., lon=9., altitude=1., is_active=True)]))
        if u.path.startswith("/station"):
            return self.send(dict(timestamps=[f(NOW)], features=[dict(properties=dict(station="11320", parameters=dict(TL=dict(data=[1.5]), SCHNEE=dict(data=[None]))))]))
        if u.path == "/tirol" and Mock.more:
            P = lambda i, **k: dict(id=f"x{i}", geometry=dict(coordinates=[float(LO[20 + i]), float(LA[20 + i]), 2100.]), properties=dict(name=f"T{i}", operator="LWD Tirol", date=NOW.astimezone(timezone(timedelta(hours=1))).isoformat(), **k))
            return self.send(dict(features=[P(0, HS=80.4, HSD24=3.2, LT=-4.), P(1, LT=-5.), P(2, WG=3)]))
        if u.path.startswith("/lombardia") and Mock.more:
            if "nf78" in u.path:
                return self.send([dict(idsensore="7", nomestazione="Bormio", lat=str(LA[30]), lng=str(LO[30]), quota="2300"), dict(idsensore="8", nomestazione="alt", lat="46", lng="10", quota="1", datastop="x")])
            loc = (NOW + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.000")
            return self.send([dict(idsensore="7", data=loc, valore="91", stato="VA"), dict(idsensore="7", data=loc, valore="-999", stato="VA")])
        if u.path.startswith("/france/Q_73") and Mock.more:
            c = "NUM_POSTE;NOM_USUEL;LAT;LON;ALTI;AAAAMMJJ;NEIGETOTX;QNEIGETOTX;NEIGETOT06;QNEIGETOT06\n"
            for k, h, q in ((2, "50", "1"), (1, "48", "1"), (60, "9", "1")):
                c += f"73001;BONNEVAL-NIVOSE;{LA[35]};{LO[35]};2700;{NOW - timedelta(days=k):%Y%m%d};60;1;{h};{q}\n"
            return self.send(gzip.compress((c + f"73002;X;45.5;6.5;900;{NOW:%Y%m%d};;;;\n").encode()))
        if u.path == "/bz" and Mock.more:
            return self.send(dict(Items=[dict(Id="1", Shortname="Kurzras", SnowHeight="66", LastUpdate=(NOW + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S"), GpsInfo=[dict(Latitude=float(LA[33]), Longitude=float(LO[33]), Altitude=2000)]), dict(Id="2", SnowHeight="--", LastUpdate="2026-01-01T00:00:00", GpsInfo=[dict(Latitude=46.6, Longitude=11., Altitude=1)])]))
        self.send(b"nein", 404)


@pytest.fixture(scope="module")
def srv():
    s = ThreadingHTTPServer(("127.0.0.1", 0), Mock)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    u = f"http://127.0.0.1:{s.server_port}"
    forecast.API = stations.API = u
    stations.SLF = u + "/slf"
    stations.TIROL, stations.LOMBARDIA, stations.FRANCE, stations.SUEDTIROL = u + "/tirol", u + "/lombardia", u + "/france", u + "/bz"
    forecast.time.sleep = lambda *_: None
    return u


@pytest.fixture()
def small(monkeypatch):
    la, lo = LA[:46], LO[:60]
    for m in (common, forecast, correct, nowcast):
        monkeypatch.setattr(m, "grid", lambda: (la, lo))
    return la, lo


@pytest.mark.parametrize("asc,order", [(True, ("time", "lat", "lon")), (False, ("lon", "lat", "time"))])
def test_fetch_any_layout(srv, small, asc, order, monkeypatch):
    monkeypatch.setattr(Mock, "asc", asc), monkeypatch.setattr(Mock, "order", order), monkeypatch.setattr(forecast, "LIMIT", 60_000)
    run, ts = forecast.latest()
    assert ts == TIMES
    got = list(forecast.fetch(ts))
    assert len(got) == len(TIMES)
    yy, xx = np.meshgrid(*small, indexing="ij")
    for k in (0, 7, 29):
        assert np.allclose(got[k][2], truth(k, yy, xx)[1], atol=1e-3)


def test_full_run(srv, small, tmp_path, monkeypatch):
    monkeypatch.setattr(forecast, "rim_mask", lambda h, w, *_: np.ones((h, w), bool))      # Testgebiet liegt neben den Alpen
    yy, xx = np.meshgrid(*small, indexing="ij")
    z = truth(0, yy, xx)[0]
    res = [dict(name="Test", km=1, t=[float(small[0][20]), float(small[1][20]), 2100], b=[float(small[0][22]), float(small[1][21]), 900])]
    st = stations.load()
    assert len(st) == 16 and next(s for s in st if s["id"] == "SX0")["d"] == 12 and "hs" not in next(s for s in st if s["id"] == "SX14")
    run, ts = forecast.latest()
    forecast.render(tmp_path, z, forecast.fetch(ts), run, ts, res, st)
    s = json.loads((tmp_path / "status.json").read_text())
    assert s["hours"] == 30 and s["check"]["n"] == 16
    a = json.loads((tmp_path / "resorts.json").read_text())[0]["s"]
    assert a[0]["c"][20] > a[1]["c"][20] >= 0 and a[0]["c"][0] == 0 and len(a[0]["c"]) == 31
    # Bilder ergeben dieselben Werte wie die Tabelle
    im = common.dec_sqrt(np.asarray(Image.open(tmp_path / "s20.webp")), common.CM_MAX)
    v = snow.at_height(im[20, 20], 2100 - z[20, 20])
    assert abs(v - a[0]["c"][20]) < 1 + .05 * v
    w = np.asarray(Image.open(tmp_path / "w05.webp"))
    assert w.shape == (46, 30, 3) and w[:23, :, 0].min() > 0

    # Archiv und Bewertung nach 24 h
    p = json.loads((tmp_path / "pred.json").read_text())
    p["start"] = (NOW - timedelta(hours=23)).isoformat()
    keep, sc = stations.score([p], st, [])
    assert not keep and sc[0]["n"] == 14 and sc[0]["obs"] == 12
    p["start"] = NOW.isoformat()
    assert stations.score([p], st, []) == ([p], [])


def test_bad_grid_is_refused(srv, small, monkeypatch):
    la, lo = small
    monkeypatch.setattr(forecast, "grid", lambda: (la + 30, lo))
    with pytest.raises(Exception):
        list(forecast.fetch(TIMES[:2]))


def test_one_network_down(srv, monkeypatch):
    monkeypatch.setattr(stations, "SLF", srv + "/weg")
    assert [s["src"] for s in stations.load()] == ["GeoSphere"]


def test_nowcast(srv, small):
    nc = nowcast.load()
    assert nc[0] == NOW and nc[2].shape == (12, 46, 60) and nc[3].min() == 1
    assert .99 < nc[2][0].min() and nc[2][0][0, 0] > nc[2][0][-1, 0]            # Norden oben
    tp = np.full((46, 60), 2., "f4")
    one = nowcast.merge(tp, NOW + timedelta(hours=1), nc)
    assert np.allclose(one, nc[2][0] * 4, rtol=1e-5)                            # erste Stunde: nur Kurzfrist
    three = nowcast.merge(tp, NOW + timedelta(hours=3), nc)
    assert (three < one).all() and (three > tp).all()                           # Übergang
    assert np.allclose(nowcast.merge(tp, NOW + timedelta(hours=4), nc), tp) and np.allclose(nowcast.merge(tp, NOW, nc), tp)


def test_nowcast_edge_fades(small):
    rr, edge = np.full((12, 46, 60), 1., "f4"), np.linspace(0, 1, 60)[None].repeat(46, 0)
    m = nowcast.merge(np.zeros((46, 60)), NOW + timedelta(hours=1), (NOW, [NOW + timedelta(minutes=15 * k) for k in range(1, 13)], rr, edge))
    assert m[0, 0] == 0 and m[0, -1] == 4 and (np.diff(m[0]) > 0).all()


def test_cache_and_main(srv, small, tmp_path, monkeypatch):
    yy, xx = np.meshgrid(*small, indexing="ij")
    (tmp_path / "terrain").mkdir()
    np.save(tmp_path / "terrain/oro.npy", truth(0, yy, xx)[0])
    common.dump(tmp_path / "areas/resorts.json", [dict(name="Test", km=1, t=[float(small[0][20]), float(small[1][20]), 2100], b=[float(small[0][22]), float(small[1][21]), 900])])
    go = lambda: forecast.main(tmp_path / "terrain", tmp_path / "areas", tmp_path / "model", tmp_path / "data", tmp_path / "live")
    big = lambda: sum(p.startswith("/grid/forecast/" + forecast.SET) for p, _ in Mock.calls)
    (tmp_path / "model").mkdir()
    (tmp_path / "model/alt.npy").write_bytes(b"x")
    go()
    n, a = big(), json.loads((tmp_path / "data/resorts.json").read_text())
    assert len(list((tmp_path / "model").glob("*.npy"))) == 30
    go()
    assert big() == n                                                           # zweiter Lauf lädt das Modell nicht neu
    assert json.loads((tmp_path / "data/resorts.json").read_text()) == a
    s = json.loads((tmp_path / "data/status.json").read_text())
    assert s["now"] == NOW.isoformat() and a[0]["s"][0]["p"][1] > 3.9
    assert len(json.loads((tmp_path / "live/stations.json").read_text())["list"]) == 16
    monkeypatch.setattr(nowcast, "load", lambda: 1 / 0)                         # Ausfall: Prognose läuft weiter
    go()
    assert json.loads((tmp_path / "data/status.json").read_text())["now"] is None
    old = forecast.saved
    monkeypatch.setattr(forecast, "saved", lambda c: old(c, TIMES[2]))          # Wetterserver weg: letzter Lauf ab der laufenden Stunde
    monkeypatch.setattr(forecast, "latest", lambda: 1 / 0)
    go()
    s = json.loads((tmp_path / "data/status.json").read_text())
    assert s["hours"] == 28 and s["start"] == TIMES[1].isoformat() and big() == n
    with pytest.raises(RuntimeError):
        old(tmp_path / "model", TIMES[-1])


def test_silent_server(srv, monkeypatch):
    calls = []

    def dead(*a, **k):
        calls.append(1)
        raise forecast.requests.ReadTimeout()
    monkeypatch.setattr(forecast.requests, "get", dead)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            forecast.get("https://tot.example/x")
    assert len(calls) == 2                                                      # nur einmal warten, dann ist der Server abgehakt
    forecast.DOWN.clear()


def test_all_networks(srv, monkeypatch):
    monkeypatch.setattr(Mock, "more", True)
    st = {s["id"]: s for s in stations.load()}
    assert st["Ax0"]["hs"] == 80 and st["Ax0"]["d"] == 3 and st["Ax0"]["t"] == -4 and "hs" not in st["Ax1"] and "Ax2" not in st
    assert st["L7"]["hs"] == 91 and "L8" not in st and abs(datetime.fromisoformat(st["L7"]["time"]) - NOW) < timedelta(minutes=1)
    assert st["F73001"]["hs"] == 48 and st["F73001"]["name"] == "Bonneval" and "F73002" not in st
    assert st["B1"]["hs"] == 66 and "B2" not in st
