"""Feste Seiten für Suchmaschinen: Startseite je Sprache, Schneehöhen der 50 bekanntesten Skigebiete, Übersicht, sitemap.xml und robots.txt.

pages.json: [Adresse, Name, Muster des Namens in OpenSkiMap]. Adressen sind für immer: Namen und Muster darf man ändern, die Adresse nicht."""
import html
import json
import math
import re
import subprocess
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from .common import ROOT

HOST = "https://snowyalps.com"
LANGS = ("de", "en", "fr", "it")
HEAD = {  # Beschreibung, Vorschautext, Überschrift beim Laden
    "de": ("Schneehöhe, Schneefall und Neuschnee der nächsten zwei Tage für über 280 Skigebiete auf einer 3D-Karte der Alpen. Kostenlos, stündlich neu.", "Wo liegt Schnee, wo schneit es gerade? 3D-Karte der Alpen, stündlich neu.", "Schneehöhe und Neuschnee in den Alpen"),
    "en": ("Snow depth, snowfall and fresh snow for the next two days at more than 280 ski areas, on a 3D map of the Alps. Free, updated hourly.", "Where is the snow, and where is it snowing right now? A 3D map of the Alps, updated hourly.", "Snow depth and fresh snow in the Alps"),
    "fr": ("Enneigement, chutes de neige et neige fraîche des deux prochains jours pour plus de 280 domaines skiables, sur une carte 3D des Alpes. Gratuit, actualisé toutes les heures.", "Où y a-t-il de la neige, où neige-t-il en ce moment ? Carte 3D des Alpes, actualisée toutes les heures.", "Enneigement et neige fraîche dans les Alpes"),
    "it": ("Altezza della neve, nevicate e neve fresca dei prossimi due giorni per oltre 280 comprensori, su una mappa 3D delle Alpi. Gratis, aggiornata ogni ora.", "Dove c’è neve e dove sta nevicando? Mappa 3D delle Alpi, aggiornata ogni ora.", "Altezza della neve e neve fresca nelle Alpi"),
}
LAND = {"AT": "Österreich", "CH": "Schweiz", "DE": "Deutschland", "FR": "Frankreich", "IT": "Italien", "SI": "Slowenien", "LI": "Liechtenstein"}
STEPS = [(10, 0xD6ECFA), (40, 0x83BFEB), (80, 0x3C87D2), (150, 0x2F4AA8), (250, 0x85215F)]  # Farben und Werte wie auf der Karte
TAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
esc = html.escape

CSS = """@font-face{font-family:Sofia;src:url(/fonts/sofia.woff2) format("woff2");font-weight:100 900;font-display:swap}
*{box-sizing:border-box}body{margin:0;background:#131d2e;color:#f3f6f9;font:500 19px/1.5 Sofia,"Arial Narrow",sans-serif}a{color:inherit;text-underline-offset:3px}a:focus-visible,button:focus-visible{outline:3px solid #ffc566;outline-offset:2px}
header,main,footer{max-width:760px;margin:0 auto;padding:0 20px}header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:4px 20px;padding-top:24px}header a{text-decoration:none}header a:hover{text-decoration:underline}.logo{font-size:21px;font-weight:800}
h1{font-size:clamp(34px,7vw,50px);font-weight:800;line-height:1.08;letter-spacing:-.012em;margin:44px 0 14px;text-wrap:balance}h2{font-size:24px;line-height:1.2;margin:44px 0 8px}p{margin:0 0 12px;max-width:62ch}.lead{font-size:22px;line-height:1.4}.soft,small{color:#b4c0cf;font-size:16px}
table{border-collapse:collapse;width:100%;margin:24px 0;font-variant-numeric:tabular-nums}th,td{text-align:right;padding:11px 0 9px 14px;border-top:1px solid #3a4a63;font-weight:500;vertical-align:baseline}th:first-child,td:first-child{text-align:left;padding-left:0}thead th{border:0;color:#b4c0cf;font-size:16px;vertical-align:bottom}td b{font-weight:800}.big b{font-size:30px;line-height:1.1}tbody th small{display:block;line-height:1.3}tbody tr:last-child>*{border-bottom:1px solid #3a4a63}
td{white-space:nowrap}i.c{display:inline-block;width:12px;height:12px;margin-right:8px}@media(max-width:520px){th,td{padding-left:10px}.list{font-size:17px}.list small{font-size:14px}.list i.c{width:9px;height:9px;margin-right:5px}.go{padding:12px 16px 10px}}thead button{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer;text-align:inherit}thead button:hover,thead [aria-sort] button{color:#fff;text-decoration:underline;text-underline-offset:3px}
.go{display:inline-block;background:#fff;color:#131d2e;font-weight:800;text-decoration:none;padding:12px 20px 10px;margin:6px 0 0}.go:hover{background:#ffc566}
ul{list-style:none;margin:0;padding:0}li{display:flex;justify-content:space-between;gap:16px;border-top:1px solid #3a4a63;padding:9px 0 7px}li:last-child{border-bottom:1px solid #3a4a63}
footer{margin-top:56px;padding-bottom:60px;font-size:15px;color:#b4c0cf}footer p{max-width:none}footer nav{display:flex;flex-wrap:wrap;gap:4px 20px;margin-bottom:16px}"""

SORT = """<script>document.querySelectorAll('thead th').forEach((h,n)=>{const b=document.createElement('button');b.textContent=h.textContent;h.replaceChildren(b);b.onclick=()=>{const T=h.closest('table').tBodies[0],v=r=>r.cells[n].dataset.v,up=n===0;document.querySelectorAll('thead th').forEach(x=>x.removeAttribute('aria-sort'));h.setAttribute('aria-sort',up?'ascending':'descending');T.append(...[...T.rows].sort((p,q)=>up?v(p).localeCompare(v(q),'de'):v(q)-v(p)))}})</script>"""


def one(pattern, new, s):
    """Genau eine Stelle ersetzen, sonst laut abbrechen."""
    s, n = re.subn(pattern, lambda m: m.expand(new) if isinstance(new, str) else new(m), s, flags=re.S)
    if n != 1:
        raise ValueError(f"{pattern}: {n} statt einer Stelle in index.html")
    return s


def texts(path):
    js = "const f=require('fs').readFileSync(process.argv[1],'utf8');console.log(JSON.stringify(new Function(f+';return TEXT')()))"
    return json.loads(subprocess.run(["node", "-e", js, str(path)], capture_output=True, text=True, check=True).stdout)


def home(lang):
    return "/" if lang == "de" else f"/{lang}/"


def languages(site):
    """Startseite in vier Sprachen aus derselben index.html, alles Übrige bleibt gemeinsam."""
    src, T = (site / "index.html").read_text(), texts(site / "text.js")
    alt = "".join(f'<link rel="alternate" hreflang="{l}" href="{HOST}{home(l)}">' for l in LANGS) + f'<link rel="alternate" hreflang="x-default" href="{HOST}/">'
    for l in LANGS:
        X, (desc, og, h1) = T[l], HEAD[l]
        s = one(r'<html lang="de">', f'<html lang="{l}">', src)
        s = one(r"<title>[^<]*</title>", lambda _: f"<title>{esc(X['title'])}</title>", s)
        s = one(r'(<meta name="description" content=")[^"]*', lambda m: m[1] + esc(desc), s)
        s = one(r'(<meta property="og:title" content=")[^"]*', lambda m: m[1] + esc(X["title"]), s)
        s = one(r'(<meta property="og:description" content=")[^"]*', lambda m: m[1] + esc(og), s)
        s = one(r'(<meta property="og:url" content=")[^"]*', lambda m: m[1] + HOST + home(l), s)
        s = one(r'<link rel="canonical"[^>]*>(<link rel="alternate"[^>]*>)*', f'<link rel="canonical" href="{HOST}{home(l)}">{alt}', s)
        s = re.sub(r'(<(\w+)\b[^>]*\bdata-t="(\w+)"[^>]*>)[^<]*(?=</\2>)', lambda m: m[1] + esc(X[m[3]], False), s)
        s = one(r'(<h2 id="ih">)[^<]*', lambda m: m[1] + esc(X["ih"], False), s)
        s = one(r'(<p id="load"[^>]*>)[^<]*', lambda m: m[1] + esc(X["load"], False), s)
        s = one(r'(<span id="leadt">)[^<]*', lambda m: m[1] + esc(h1, False), s)
        s = one(r'<option value="' + l + '"', f'<option value="{l}" selected', s)
        out = site / home(l).strip("/") / "index.html"
        out.parent.mkdir(exist_ok=True)
        out.write_text(s)


def slugs(resorts):
    """Kennungen hinter dem # der Karte, gleich gerechnet wie in app.js."""
    seen, out = {}, []
    for r in resorts:
        a = "".join(c for c in unicodedata.normalize("NFD", r.get("short") or r["name"]) if not 0x300 <= ord(c) <= 0x36F).replace("ß", "ss").lower()
        a = re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", a))
        seen[a] = seen.get(a, 0) + 1
        out.append(f"{a}-{seen[a]}" if seen[a] > 1 else a)
    return out


num = lambda v, d=0: f"{v:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
about = lambda v: int(v + .5) if v < 10 else int(v / 5 + .5) * 5
fresh = lambda v: "0" if v < .5 else "+" + num(v, 1 if v < 3 else 0)
colour = lambda v: "#" + "".join(f"{round(np.interp(v, [a for a, _ in STEPS], [c >> k & 255 for _, c in STEPS])):02x}" for k in (16, 8, 0))
local = lambda s: datetime.fromisoformat(s).astimezone(ZoneInfo("Europe/Berlin"))
stamp = lambda d: f"{TAGE[d.weekday()]}, {d.day}.{d.month}.{d.year}, {d:%H:%M} Uhr"


def values(r, st):
    """Je Berg und Tal: Schneehöhe jetzt, Neuschnee der nächsten 48 Stunden; dazu die Stunden, die der Modelllauf hergibt."""
    t = max(0, min(st["hours"], (datetime.fromisoformat(st["made"]) - datetime.fromisoformat(st["start"])) / timedelta(hours=1)))
    hours = min(48, int(st["hours"] - t))

    def at(c, x):
        i = min(int(x), len(c) - 2)
        return c[i] + (c[i + 1] - c[i]) * (x - i)
    return [(None if d is None else d + at(s["c"], t), max(0, at(s["c"], t + hours) - at(s["c"], t))) for d, s in zip(r.get("d") or (None, None), r["s"])], hours


def km(a, b):
    x = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6371 * math.hypot(x, math.radians(b[0] - a[0]))


def page(site, path, title, desc, body, extra=""):
    index = (site / "index.html").read_text()
    count = re.search(r"<script>(?:(?!</script>).)*goatcounter(?:(?!</script>).)*</script>", index, re.S)
    credit = one(r'.*<p id="credit"[^>]*>(.*?)</p>.*', r"\1", index)
    legal = "".join(f'<a href="/{f}.html">{n}</a>' for f, n in (("impressum", "Impressum"), ("datenschutz", "Datenschutz")) if (site / f"{f}.html").exists())
    out = site / path.strip("/") / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>{esc(title)}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="{esc(desc)}">
<meta name="theme-color" content="#131d2e">
<link rel="canonical" href="{HOST}{path}">
<link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="icon" href="/icon-48.png" sizes="48x48"><link rel="apple-touch-icon" href="/icon-180.png">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:type" content="website"><meta property="og:url" content="{HOST}{path}"><meta property="og:image" content="{HOST}/preview.jpg"><meta name="twitter:card" content="summary_large_image">
<style>{CSS}</style>{extra}
{count[0] if count else ''}
</head>
<body>
<header><a class="logo" href="/">SnowyAlps</a><a href="/schneehoehen/">Alle Schneehöhen</a></header>
<main>
{body}
</main>
<footer><nav><a href="/">3D-Karte der Alpen</a><a href="/schneehoehen/">Schneehöhen</a>{legal}</nav><p>{credit}</p></footer>
</body>
</html>
""")


def areas(site, data, terrain):
    """Eine Seite je Skigebiet und die Übersicht. Fehlt ein Gebiet in den Daten, bleibt seine Seite mit einem Hinweis stehen."""
    st, resorts = (json.loads((data / f).read_text()) for f in ("status.json", "resorts.json"))
    cams = json.loads((terrain / "webcams.json").read_text()) if (terrain / "webcams.json").exists() else {}
    hashes, when, rows = slugs(resorts), stamp(local(st["made"])), []
    for slug, name, pattern in json.loads((ROOT / "pages.json").read_text()):
        i = next((i for i, r in enumerate(resorts) if re.search(pattern, r["name"])), None)
        if i is None:
            print(f"::warning::Seite {slug}: Skigebiet nicht in den Daten")
        r = None if i is None else resorts[i]
        rows.append(dict(slug=slug, name=name, r=r, hash=r and hashes[i], v=values(r, st) if r else ([(None, None)] * 2, 48)))
    hours = min(48, max(x["v"][1] for x in rows))
    dot = lambda v: f'<i class="c" style="background:{colour(v)}"></i>'
    cm = lambda v: "–" if v is None else f"{dot(v) if v >= 5 else ''}<b>{about(v)}</b> cm"
    span = lambda r: f'{num(r["b"][2])} bis {num(r["t"][2])} m'
    land = lambda r: " und ".join(LAND.get(l, l) for l in r["land"])
    for x in rows:
        r, name, path = x["r"], x["name"], f"/schneehoehe/{x['slug']}/"
        (top, new), (low, lnew) = x["v"][0]
        crumbs = json.dumps({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": k + 1, "name": n, "item": HOST + u} for k, (n, u) in enumerate((("SnowyAlps", "/"), ("Schneehöhen", "/schneehoehen/"), (name, path)))]}, ensure_ascii=False)
        title = f"Schneehöhe {name}: Berg, Tal und Neuschnee | SnowyAlps"
        if top is None:
            lead, desc = f"Für {name} liegt gerade keine Schätzung der Schneehöhe vor.", f"Schneehöhe und Neuschnee in {name}, stündlich neu berechnet."
        else:
            a, b = about(top), about(low) if low is not None else None
            valley = "" if b is None else ", im Tal liegt keiner" if b == 0 else f", im Tal etwa {b} cm"
            snow = f"In den nächsten {hours} Stunden kommen am Berg etwa {fresh(new)[1:]} cm Neuschnee dazu." if new >= .5 else f"In den nächsten {hours} Stunden ist kein nennenswerter Neuschnee in Sicht."
            lead = f"Am Berg liegen geschätzt etwa {a} cm Schnee{valley}. {snow}"
            d = local(st["made"])
            desc = f"{name}: am Berg etwa {a} cm Schnee{valley} (geschätzt, {d.day}.{d.month}.{d.year}). Dazu Neuschnee der nächsten {hours} Stunden und 3D-Karte, stündlich neu."
        body = [f"<h1>Schneehöhe {esc(name)}</h1>", f'<p class="lead">{esc(lead)}</p>', f'<p class="soft">Stand: {when}</p>']
        if r:
            body.append(f"""<table><thead><tr><th></th><th scope="col">Berg</th><th scope="col">Tal</th></tr></thead><tbody>
<tr class="big"><th scope="row">Schneehöhe<small>geschätzt</small></th><td>{cm(top)}</td><td>{cm(low)}</td></tr>
<tr class="big"><th scope="row">Neuschnee<small>nächste {hours} Stunden</small></th><td><b>{fresh(new)}</b> cm</td><td><b>{fresh(lnew)}</b> cm</td></tr>
<tr><th scope="row">Höhenlage</th><td>{num(r['t'][2])} m</td><td>{num(r['b'][2])} m</td></tr></tbody></table>""")
        body.append(f'<p><a class="go" href="/{"#" + x["hash"] if r else ""}">{esc(name)} auf der 3D-Karte ansehen</a></p>')
        if r:
            more = [f'<a href="{esc(u)}" rel="noopener">{n}</a>' for u, n in ((r.get("web"), "Website des Skigebiets"), (cams.get(r["id"]), "Webcam")) if u]
            full = "" if r["name"] == name else f" Die Werte gelten für {esc(r['name'])}."
            body.append(f"<h2>Das Skigebiet</h2><p>Das Gebiet liegt in {esc(land(r)).replace('Schweiz', 'der Schweiz')} und hat rund {num(r['km'])} km Piste zwischen {num(r['b'][2])} und {num(r['t'][2])} m.{full}</p>" + (f"<p>{', '.join(more)}</p>" if more else ""))
            n = r.get("near")
            if n:
                t = local(n["time"])
                body.append(f"<h2>Nächste Messstation</h2><p>{esc(n['name'])} auf {num(n['alt'])} m, {num(n['km'])} km entfernt: {num(n['hs'])} cm Schnee, gemessen am {t.day}.{t.month}. um {t.hour}:{t:%M} Uhr.</p>")
            near = sorted((km(r["t"], y["r"]["t"]), y["name"], y) for y in rows if y["r"] and y is not x)[:5]
            body.append("<h2>Skigebiete in der Nähe</h2><ul>" + "".join(f'<li><span><a href="/schneehoehe/{y["slug"]}/">{esc(q)}</a> <small>{num(k)} km</small></span><span>{cm(y["v"][0][0][0])}</span></li>' for k, q, y in near) + "</ul>")
        body.append("<h2>So entstehen die Werte</h2><p>Die Schneehöhe ist aus den Messstationen im Umkreis geschätzt und auf die Höhe von Berg und Tal umgerechnet, dazu kommt der Neuschnee der Prognose. Sie wurde nicht im Skigebiet selbst gemessen. Verwehung und Kunstschnee fehlen, auf präparierten Pisten kann es anders aussehen.</p><p>Nicht für Touren- oder Lawinenentscheidungen verwenden.</p>")
        page(site, path, title, desc, "\n".join(body), f'\n<script type="application/ld+json">{crumbs}</script>')
    rows.sort(key=lambda x: -(x["v"][0][0][0] or 0))
    cell = lambda v, s: f'<td data-v="{-1 if v is None else round(v, 1)}">{s}</td>'
    line = lambda x: f'<tr><th scope="row" data-v="{esc(x["name"])}"><a href="/schneehoehe/{x["slug"]}/">{esc(x["name"])}</a>' + (f'<small>{esc(land(x["r"]))}, {span(x["r"])}</small>' if x["r"] else "") + "</th>" + \
        cell(x["v"][0][0][0], cm(x["v"][0][0][0])) + cell(x["v"][0][1][0], cm(x["v"][0][1][0])) + cell(x["v"][0][0][1], "–" if x["v"][0][0][1] is None else f"<b>{fresh(x['v'][0][0][1])}</b> cm") + "</tr>"
    best = [x for x in rows if x["v"][0][0][0] is not None][:3]
    page(site, "/schneehoehen/", "Schneehöhen in den Alpen: 50 Skigebiete im Vergleich | SnowyAlps",
         "Aktuelle Schneehöhen am Berg und im Tal sowie Neuschnee der nächsten zwei Tage für 50 bekannte Skigebiete in den Alpen, stündlich neu.",
         "<h1>Schneehöhen in den Alpen</h1>" + (f'<p class="lead">50 bekannte Skigebiete im Vergleich. Am meisten Schnee am Berg haben gerade {esc(best[0]["name"])}, {esc(best[1]["name"])} und {esc(best[2]["name"])}.</p>' if len(best) == 3 else "") +
         f'<p class="soft">Alle Werte sind aus Messstationen geschätzt. Stand: {when}</p>'
         f'<table class="list"><thead><tr><th scope="col">Skigebiet</th><th scope="col" aria-sort="descending">Berg</th><th scope="col">Tal</th><th scope="col">Neu in {hours} Std.</th></tr></thead><tbody>' + "\n".join(map(line, rows)) +
         '</tbody></table><p>Über 280 Skigebiete findest du auf der Karte.</p><p><a class="go" href="/">3D-Karte öffnen</a></p>' + SORT)
    return st["made"]


def sitemap(site, made):
    day = datetime.fromisoformat(made).isoformat()
    alt = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{HOST}{home(l)}"/>' for l in LANGS) + f'<xhtml:link rel="alternate" hreflang="x-default" href="{HOST}/"/>'
    urls = [(home(l), alt) for l in LANGS] + [("/schneehoehen/", "")] + [(f"/schneehoehe/{s}/", "") for s, *_ in json.loads((ROOT / "pages.json").read_text())]
    (site / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(f"<url><loc>{HOST}{u}</loc><lastmod>{day}</lastmod>{a}</url>" for u, a in urls) + "\n</urlset>\n")
    (site / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {HOST}/sitemap.xml\n")


def main(site):
    site = Path(site)
    languages(site)
    sitemap(site, areas(site, site / "data", site / "terrain"))
    print("Seiten:", len(list(site.glob("schneehoehe/*/index.html"))), "Skigebiete, Übersicht,", len(LANGS), "Sprachen")


if __name__ == "__main__":
    main(sys.argv[1])
