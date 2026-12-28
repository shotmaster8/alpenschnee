import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from pipeline import legal, pages

ROOT = Path(__file__).parents[1]
FEST = """
    madonna-di-campiglio la-plagne les-arcs groeden saalbach-hinterglemm st-anton
    lech-zuers val-thorens skiwelt-wilder-kaiser flachau wagrain ischgl
    tignes-val-disere schladming alpe-dhuez soelden chamonix kitzbuehel
    serfaus-fiss-ladis courchevel meribel les-menuires zermatt zillertal-arena
    kronplatz alta-badia canazei les-deux-alpes flaine arosa-lenzerheide
    davos-parsenn livigno grindelwald-wengen serre-chevalier avoriaz verbier
    st-moritz adelboden-lenk mayrhofen silvretta-montafon hochzillertal-hochfuegen kitzsteinhorn
    stubaier-gletscher sestriere laax gstaad garmisch-classic obertauern
    obergurgl-hochgurgl zell-am-see
""".split()


def test_adressen_bleiben():
    """Diese Adressen stehen bei Google. Neue dürfen dazukommen, keine darf verschwinden."""
    now = [p[0] for p in json.loads((ROOT / "pages.json").read_text())]
    assert set(FEST) <= set(now) and len(set(now)) == len(now) and all(re.fullmatch(r"[a-z0-9-]+", s) for s in now)


@pytest.fixture()
def site(tmp_path):
    for f in ("index.html", "text.js"):
        shutil.copy(ROOT / "site" / f, tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "terrain").mkdir()
    s = lambda e: dict(c=[k * e for k in range(56)])
    r = lambda name, d, x: dict(id=name, name=name, short=name, land=["CH"], km=50.4, t=[46.8, x, 2854], b=[46.7, x, 1243], web="https://a.ch/?a&b", s=[s(.5), s(0)], d=d, near=dict(name="Weiss<fluh", alt=2540, hs=103, km=7, time="2026-01-05T06:00:00+00:00"))
    (tmp_path / "data/resorts.json").write_text(json.dumps([r("Arosa Lenzerheide", [99.6, 0.2], 9.6), r("Laax", [None, None], 9.2), r("Laax", [1, 1], 9.2)]))
    (tmp_path / "data/status.json").write_text(json.dumps(dict(hours=55, made="2026-01-05T10:30+00:00", start="2026-01-05T09:00:00+00:00")))
    legal.build(tmp_path, "Vor Nach\na@b.de")
    pages.main(tmp_path)
    return tmp_path


def test_sprachen(site):
    T = pages.texts(site / "text.js")
    for l in pages.LANGS:
        x = (site / pages.home(l).strip("/") / "index.html").read_text()
        assert f'<html lang="{l}">' in x and f'rel="canonical" href="https://snowyalps.com{pages.home(l)}"' in x
        assert x.count('rel="alternate"') == 5 and T[l]["title"] in x and T[l]["about"] in x and T[l]["priv"] in x and x.count("goatcounter.com") == 1
        assert '<base href="/">' in x and x.index("<base") < x.index("href=\"icon.svg")


def test_skigebiet(site):
    x = (site / "schneehoehe/arosa-lenzerheide/index.html").read_text()
    assert "<title>Schneehöhe Arosa Lenzerheide" in x and "etwa 100 cm Schnee, im Tal liegt keiner" in x and "etwa 24 cm Neuschnee" in x
    assert "geschätzt" in x and "2.854 m" in x and "11:30 Uhr" in x and 'href="/#arosa-lenzerheide"' in x and "Weiss&lt;fluh" in x and "a&amp;b" in x
    assert 'href="/schneehoehe/laax/"' in x and "GeoSphere Austria" in x and "goatcounter.com" in x
    assert "keine Schätzung" in (site / "schneehoehe/laax/index.html").read_text()
    assert "keine Schätzung" in (site / "schneehoehe/zermatt/index.html").read_text()      # nicht in den Daten: Seite bleibt


def test_uebersicht_und_sitemap(site):
    x = (site / "schneehoehen/index.html").read_text()
    urls = [e.text for e in ET.parse(site / "sitemap.xml").iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    assert len(urls) == 4 + 1 + len(json.loads((ROOT / "pages.json").read_text()))
    for u in urls:
        p = u.removeprefix(pages.HOST)
        assert (site / p.strip("/") / "index.html").exists() and ("/schneehoehe/" not in p or f'href="{p}"' in x)
    assert "Sitemap: https://snowyalps.com/sitemap.xml" in (site / "robots.txt").read_text()


def test_kennung_wie_in_der_karte():
    assert pages.slugs([dict(name="4 Vallées – Verbier"), dict(name="x", short="Großarl & Co."), dict(name="Laax"), dict(name="Laax")]) == ["4-vallees-verbier", "grossarl-co", "laax", "laax-2"]
