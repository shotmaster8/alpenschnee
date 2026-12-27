from pipeline import webcams as W

HOME = "https://www.berg.at/de"
HTML = """<a href="/de/winter/webcams" title="x"><span>Webcams</span></a><a href="https://webtv.feratel.com/webtv/?cam=1">Livecam Gipfel</a>
<a href="/bild-webcam.jpg">Webcam</a><a href="/de">Webcam</a><a href="/preise">Preise</a><a href="https://facebook.com/webcam">Webcam</a>"""


class R:
    status_code, headers = 200, {"content-type": "text/html; charset=utf-8"}
    encoding = "utf-8"

    def __init__(self, url, text):
        self.url, self.text = url, text


def test_rank_prefers_own_page():
    p = W.Links(HOME)
    p.feed(HTML)
    assert W.rank(p.out, HOME) == ["https://www.berg.at/de/winter/webcams", "https://webtv.feratel.com/webtv/?cam=1"]


def test_only_working_links(monkeypatch):
    pages = {HOME: R(HOME, HTML), "https://webtv.feratel.com/webtv/?cam=1": R("https://webtv.feratel.com/webtv/?cam=1", "Livecam")}
    monkeypatch.setattr(W, "allowed", lambda u: True)
    monkeypatch.setattr(W, "get", pages.get)
    assert W.find(HOME) == "https://webtv.feratel.com/webtv/?cam=1"           # erste Seite tot, zweite geht
    assert W.find("https://tot.at") is None and W.find(None) is None
    codes = {"https://weg.at": 404, "https://zu.at": 403, HOME: 200}          # von Hand geprüfte Links: nur weg, wenn es die Seite nicht mehr gibt
    monkeypatch.setattr(W.requests, "get", lambda u, **k: type("A", (), {"status_code": codes[u]}))
    assert W.find(HOME, "https://weg.at") is None and W.find(HOME, "https://zu.at") == "https://zu.at" and W.find(None, HOME) == HOME
