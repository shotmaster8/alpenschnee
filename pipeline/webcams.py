"""Webcam-Link je Skigebiet: der Link, den das Gebiet auf seiner eigenen Startseite setzt. Jeder wird aufgerufen, ohne Treffer gibt es keinen."""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests

from .common import ROOT, dump

UA = "alpenschnee-linkcheck (+https://github.com/shotmaster8/alpenschnee)"
CAM = re.compile(r"web-?\s?cams?|livecams?|live-?\s?cams?|webkamera", re.I)
BAD = re.compile(r"\.(jpe?g|png|webp|pdf|mp4)(\?|$)|facebook|instagram|youtube|mailto:|javascript:", re.I)


class Links(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.out, self.a = base, [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "base" and a.get("href"):
            self.base = urljoin(self.base, a["href"])
        if tag == "a":
            self.close_a()
            if a.get("href"):
                self.a = [a["href"], " ".join(filter(None, (a.get("title"), a.get("aria-label"))))]

    def handle_data(self, d):
        if self.a:
            self.a[1] += " " + d

    def handle_endtag(self, tag):
        if tag == "a":
            self.close_a()

    def close_a(self):
        if self.a:
            self.out.append((urljoin(self.base, self.a[0].strip()), re.sub(r"\s+", " ", self.a[1]).strip()))
        self.a = None


site = lambda u: ".".join((urlsplit(u).hostname or "").split(".")[-2:])


def rank(links, home):
    """Beste Webcam-Links zuerst: eigene Seite, Wort in Adresse und Text, kurze Adresse."""
    r = {}
    for u, t in links:
        u = u.split("#")[0]
        path = urlsplit(u).path + "?" + urlsplit(u).query
        if not u.startswith("http") or BAD.search(u) or len(t) > 80 or u.rstrip("/") == home.rstrip("/"):
            continue
        n = 2 * bool(CAM.search(path)) + 2 * bool(CAM.search(t))
        if n:
            q = (n + (site(u) == site(home)), -len(u))
            r[u] = max(r.get(u, q), q)
    return sorted(r, key=r.get, reverse=True)


def get(u):
    r = requests.get(u, timeout=20, headers={"User-Agent": UA, "Accept-Language": "de,en;q=0.7"})
    return r if r.status_code == 200 and "html" in r.headers.get("content-type", "") else None


def allowed(u):
    try:
        r = requests.get(urljoin(u, "/robots.txt"), timeout=15, headers={"User-Agent": UA})
        if r.status_code != 200 or "html" in r.headers.get("content-type", ""):
            return True
        p = RobotFileParser()
        p.parse(r.text.splitlines())
        return p.can_fetch(UA, u)
    except requests.RequestException:
        return False


def find(home, fixed=None):
    """Geprüfter Webcam-Link oder None."""
    try:
        if fixed:
            # von Hand geprüft: nur streichen, wenn es die Seite nicht mehr gibt
            return None if requests.get(fixed, timeout=20, headers={"User-Agent": UA}, stream=True).status_code in (404, 410) else fixed
        if not home or not allowed(home):
            return None
        r = get(home)
        if not r:
            return None
        r.encoding = r.apparent_encoding if "charset" not in r.headers.get("content-type", "").lower() else r.encoding
        p = Links(r.url)
        p.feed(r.text)
        p.close_a()
        for u in rank(p.out, r.url)[:3]:
            c = get(u)
            if c and CAM.search(c.text) and c.url.rstrip("/") != r.url.rstrip("/"):
                return u
    except (requests.RequestException, ValueError, AssertionError) as e:
        print("Webcam:", home, repr(e)[:90], file=sys.stderr)
    return fixed or None


def main(areas):
    f = Path(areas) / "webcams.json"
    A = json.loads((Path(areas) / "resorts.json").read_text())
    old = json.loads(f.read_text()) if f.exists() else {}
    hand = [(re.compile(k, re.I), v) for k, v in json.loads((ROOT / "webcams.json").read_text()).items()]
    fixed = {a["id"]: next((v for k, v in hand if k.search(a["name"])), None) for a in A}
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(lambda a: "" if fixed[a["id"]] == "" else find(a.get("web"), fixed[a["id"]]), A))
    out = {}
    for a, u in zip(A, got):
        if u or u is None and not a.get("web") and old.get(a["id"]):
            out[a["id"]] = u or old[a["id"]]
    dump(f, out)
    print(f"{len(out)} von {len(A)} Skigebieten mit Webcam, {sum('web' in a for a in A)} mit eigener Website")


if __name__ == "__main__":
    main(sys.argv[1])
