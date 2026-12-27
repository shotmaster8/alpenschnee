from pathlib import Path

from pipeline.legal import build

SITE = Path(__file__).parents[1] / "site" / "index.html"


def test_ohne_oder_unvollstaendig_passiert_nichts(tmp_path):
    (tmp_path / "index.html").write_text(SITE.read_text())
    for t in ("", None, "Name\nStr. 1\na@b.de", "Name\nStr. 1\n12345 Ort"):
        assert not build(tmp_path, t)
    assert (tmp_path / "index.html").read_text() == SITE.read_text() and len(list(tmp_path.iterdir())) == 1


def test_seiten_links_und_zaehler(tmp_path):
    (tmp_path / "index.html").write_text(SITE.read_text())
    assert build(tmp_path, "Vor <Nach>\r\nWeg 1\r\n12345 Ort\r\na@b.de\r\n")
    i, d, x = ((tmp_path / f).read_text() for f in ("impressum.html", "datenschutz.html", "index.html"))
    assert "Vor &lt;Nach&gt;<br>Weg 1<br>12345 Ort" in i and "mailto:a@b.de" in i and "GoatCounter" in d and "GitHub Pages" in d
    assert x.count("impressum.html") == 1 and x.count("datenschutz.html") == 1 and x.count("snowyalps.goatcounter.com") == 1


def test_nur_name_und_mail(tmp_path):
    (tmp_path / "index.html").write_text(SITE.read_text())
    assert build(tmp_path, "Vor Nach\na@b.de")
    x = (tmp_path / "index.html").read_text()
    assert not (tmp_path / "impressum.html").exists() and "impressum.html" not in x
    assert "Vor Nach<br>" in (tmp_path / "datenschutz.html").read_text() and x.count("datenschutz.html") == 1 and "goatcounter.com" in x
