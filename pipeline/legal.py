"""Impressum, Datenschutz und Besucherzählung einbauen. Die Anschrift kommt aus dem GitHub-Secret IMPRESSUM und steht nie im Repository.

Inhalt des Secrets, je eine Zeile: Name, Straße Nr, PLZ Ort, E-Mail. Nur Name und E-Mail: Datenschutz und Zählung ohne Impressum. Ohne Secret passiert nichts."""
import html
import os
import sys
from pathlib import Path


def read(text):
    """(Anschrift als Zeilen, E-Mail) oder None, wenn etwas fehlt."""
    z = [html.escape(l.strip()) for l in (text or "").splitlines() if l.strip()]
    mail = [l for l in z if "@" in l]
    rest = [l for l in z if "@" not in l]
    return (rest, mail[0]) if len(mail) == 1 and (len(rest) == 1 or len(rest) >= 3) else None


def build(S, text):
    got = read(text)
    if not got:
        return False
    who, mail = "<br>".join(got[0]), got[1]
    m=f'<a href="mailto:{mail}">{mail}</a>'
    css='''@font-face{font-family:Sofia;src:url(fonts/sofia.woff2) format("woff2");font-weight:100 900}*{box-sizing:border-box}body{margin:0;background:#131d2e;color:#f3f6f9;font:500 19px/1.5 Sofia,"Arial Narrow",sans-serif}main{max-width:680px;margin:0 auto;padding:36px 20px 70px}h1{font-size:40px;font-weight:800;line-height:1.1}h2{font-size:23px;margin:32px 0 6px}a{color:inherit}.back{font-weight:800;font-size:21px;text-decoration:none}hr{border:0;border-top:1px solid #3a4a63;margin:52px 0 0}p{margin:0 0 12px}'''
    page=lambda t,b:f'<!DOCTYPE html>\n<html lang="de"><head><meta charset="utf-8"><title>{t} – SnowyAlps</title><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><style>{css}</style></head><body><main><a class="back" href="./">SnowyAlps</a>{b}</main></body></html>\n'
    full = len(got[0]) > 1
    if full:
        (S/'impressum.html').write_text(page('Impressum',f'<h1>Impressum</h1><p>Angaben gemäß § 5 DDG</p><p>{who}</p><p>E-Mail: {m}</p><hr><div lang="en"><h1>Legal notice</h1><p>{who}</p><p>Email: {m}</p></div>'))
    GH='<a href="https://docs.github.com/de/site-policy/privacy-policies/github-general-privacy-statement">GitHub</a>';GC='<a href="https://www.goatcounter.com/help/privacy">GoatCounter</a>'
    de=f'''<h1>Datenschutz</h1><p>Diese Website setzt keine Cookies und zeigt keine Werbung.</p><h2>Verantwortlich</h2><p>{who}<br>{m}</p>
<h2>Hosting bei GitHub Pages</h2><p>Die Seite liegt bei GitHub Pages (GitHub, Inc., USA). Beim Aufruf verarbeitet GitHub technisch notwendige Daten und speichert die IP-Adresse aus Sicherheitsgründen. Rechtsgrundlage ist das berechtigte Interesse an einem sicheren und zuverlässigen Betrieb (Art. 6 Abs. 1 lit. f DSGVO). Mehr dazu in der Datenschutzerklärung von {GH}.</p>
<h2>Besucherzählung mit GoatCounter</h2><p>Ich zähle Seitenaufrufe mit GoatCounter, um zu sehen, wie viel die Karte genutzt wird. Gezählt werden Seite, verweisende Website, Browser, Betriebssystem, Bildschirmbreite, Sprache und Land. GoatCounter setzt keine Cookies und speichert keine IP-Adressen. Um Mehrfachaufrufe zu erkennen, wird aus IP-Adresse und Browserkennung für höchstens acht Stunden eine zufällige Nummer im Arbeitsspeicher gebildet. Die Server stehen in Deutschland und Finnland. Rechtsgrundlage ist das berechtigte Interesse an einer einfachen Statistik (Art. 6 Abs. 1 lit. f DSGVO). Mehr dazu bei {GC}.</p>
<h2>Gespeicherte Sprache</h2><p>Wählst du eine Sprache, merkt sich dein Browser diese Wahl auf deinem Gerät. Sie wird nicht übertragen.</p>
<h2>Links</h2><p>Links zu Skigebieten, Webcams und TikTok führen zu anderen Anbietern. Daten fließen dorthin erst, wenn du einen Link anklickst.</p>
<h2>Deine Rechte</h2><p>Du kannst Auskunft, Berichtigung, Löschung und Einschränkung der Verarbeitung verlangen, der Verarbeitung widersprechen und dich bei einer Datenschutzbehörde beschweren. Schreib dafür an {m}.</p>'''
    en=f'''<hr><div lang="en"><h1>Privacy</h1><p>This website sets no cookies and shows no ads.</p><h2>Controller</h2><p>{who}<br>{m}</p><h2>Hosting</h2><p>The site is hosted on GitHub Pages (GitHub, Inc., USA). GitHub logs and stores visitors’ IP addresses for security purposes. Legal basis: legitimate interest in secure operation (Art. 6(1)(f) GDPR). See {GH}.</p><h2>Visitor counting</h2><p>Page views are counted with GoatCounter: page, referring site, browser, operating system, screen width, language and country. It sets no cookies and stores no IP addresses. To recognise repeat views, a random number is kept in memory for up to eight hours. Servers are in Germany and Finland. Legal basis: legitimate interest in simple statistics (Art. 6(1)(f) GDPR). See {GC}.</p><h2>Language, links and your rights</h2><p>Your language choice is stored only on your device. Links to ski areas, webcams and TikTok lead to other providers. You can request access, correction, deletion or restriction, object to processing and complain to a data protection authority. Write to {m}.</p></div>'''
    (S/'datenschutz.html').write_text(page('Datenschutz',de+en))
    p=S/'index.html';s=p.read_text()
    if 'datenschutz.html' not in s:
        s=s.replace('<nav id="foot">','<nav id="foot">'+('<a href="impressum.html" data-t="imp">Impressum</a>' if full else '')+'<a href="datenschutz.html" data-t="priv">Datenschutz</a>',1)
        s=s.replace('<script src="text.js" defer></script>','<script>if(!new URLSearchParams(location.search).has("karte")){var g=document.createElement("script");g.async=true;g.src="https://gc.zgo.at/count.js";g.dataset.goatcounter="https://snowyalps.goatcounter.com/count";document.head.append(g)}</script>\n<script src="text.js" defer></script>',1);p.write_text(s)

    if s.count('impressum.html') != full or s.count('datenschutz.html') != 1 or s.count('goatcounter.com') != 1:
        raise ValueError('Links oder Zählung fehlen in index.html')
    return True


if __name__ == "__main__":
    t = os.environ.get("IMPRESSUM", "")
    if build(Path(sys.argv[1]), t):
        print("Datenschutz und Zählung eingebaut" + (", mit Impressum" if len(read(t)[0]) > 1 else ", ohne Impressum"))
    elif t.strip():
        print("::warning::Secret IMPRESSUM unvollständig: Name, Straße, Ort und E-Mail je in eine Zeile")
