# SnowyAlps

**Live: https://snowyalps.com**

3D-Karte der Alpen mit Neuschneeprognose, Schneefall, Regen, gemessenen Schneehöhen und kleinen Skifahrern als Deko. GitHub Actions hält sie aktuell, GitHub Pages zeigt sie an.

## Einrichten

1. Repository **öffentlich** anlegen, Hauptzweig `main`, und diese Dateien hineinlegen.
2. Unter *Settings → Pages → Build and deployment → Source* **GitHub Actions** wählen.
3. Unter *Actions → Prognose aktualisieren* auf **Run workflow** klicken.

Der erste Lauf lädt das Höhenmodell der Alpen und dauert länger. Danach steht die Karte unter `https://<name>.github.io/<repository>/`.

## Was wann läuft

| Schritt | Wann |
|---|---|
| Kurzfristprognose und Messwerte holen, Karte neu rechnen und veröffentlichen | alle 30 Minuten |
| Wettermodell laden | bei jedem neuen Lauf, etwa alle 3 Stunden |
| Skigebiete laden | einmal je Woche |
| Gelände bauen | einmal, danach aus dem Cache |

GitHub startet geplante Läufe bei hoher Last verspätet. In öffentlichen Repositories schaltet GitHub Zeitpläne nach 60 Tagen ohne Aktivität ab, dann unter *Actions* wieder einschalten.

## Aufbau

- `pipeline/snow.py`: Schneephysik
- `pipeline/forecast.py`: Abruf des 1-km-Gitters, Bilder für die Karte, Temperaturprüfung
- `pipeline/nowcast.py`: Kurzfristprognose für die nächsten drei Stunden (Österreich und Nachbargebiete)
- `pipeline/depth.py`: Schneehöhe im Gelände, geschätzt aus den Messstationen
- `pipeline/stations.py`: gemessene Schneehöhen, tägliche Prüfung der Neuschneeprognose
- `pipeline/terrain.py`: Höhenmodell, Kacheln, Modellhöhen
- `pipeline/webcams.py`: Webcam-Links von den eigenen Websites der Skigebiete, jeder geprüft; `webcams.json` ergänzt oder ersetzt einzelne von Hand (Muster des Namens → Link, leer = keiner)
- `pipeline/roads.py`: große Straßen und Talstädte aus dem OpenStreetMap-Auszug „Alps“ von Geofabrik, höchstens einmal je Monat neu
- `pipeline/pages.py`: Startseite je Sprache (`/en/`, `/fr/`, `/it/`), Schneehöhen von 50 Skigebieten, Übersicht, `sitemap.xml`. Die Gebiete stehen in `pages.json`; die Adressen dort **nie ändern**, sonst laufen Links ins Leere
- `pipeline/areas.py`: alle Skigebiete aus OpenSkiMap, einmal je Woche neu
- Nur die Karte zum Einbetten: `?karte`, mit Hintergrundfarbe `?karte&grund=ffffff`
- `config.json`: Kartenausschnitt
- `site/`: die Webseite; die anderen Sprachen entstehen erst beim Veröffentlichen
- `tests/`: `pip install pytest "pandas<3" swe2hs && python -m pytest`

## So wird gerechnet

1. Aus den Nachbarzellen folgt stündlich, wie sich Temperatur und Taupunkt mit der Höhe ändern, auch bei Inversion.
2. Der Schneeanteil ist auf Modellhöhe genau der des Wettermodells: Gesamtniederschlag minus Regen. Der Parameter `sf` allein reicht nicht, ihm fehlt der Graupel. Für andere Höhen verschiebt ihn die Feuchtkugeltemperatur.
3. Aktuelle Messwerte korrigieren die Temperatur, zum Beispiel bei Kaltluft im Tal. Das geschieht nur, wenn es an ausgelassenen Stationen nachweislich hilft (`pipeline/correct.py`).
4. In den ersten drei Stunden kommt die Niederschlagsmenge aus der Kurzfristprognose, dann weich aus dem Wettermodell.
5. Neuschneedichte nach Hedstrom und Pomeroy (1998), Setzen nach SWE2HS (Aschauer et al. 2023), Schmelze 3 mm je Tag und Grad über null.

## Grenzen

Die Schneehöhe ist aus Messstationen geschätzt (mittlerer Fehler steht auf der Seite), für Piemont, Aostatal und Venetien fehlen offene Messwerte. Verwehung, Kunstschnee und Schmelze durch Sonne fehlen. Nicht für Lawinen- oder Tourenentscheidungen verwenden.

## Daten

- Prognose und Messwerte Österreich: GeoSphere Austria, CC BY 4.0
- Messwerte Schweiz: WSL-Institut für Schnee- und Lawinenforschung SLF, [www.slf.ch](https://www.slf.ch), CC BY 4.0
- Messwerte Tirol: Lawinenwarndienst Tirol und Partner, CC BY 4.0
- Messwerte Frankreich: Météo-France, Licence Ouverte 2.0
- Messwerte Lombardei: ARPA Lombardia, dati.lombardia.it
- Messwerte Südtirol: Open Data Hub
- Straßen und Orte: © OpenStreetMap-Mitwirkende, ODbL
- Skigebiete: © OpenStreetMap-Mitwirkende, über [OpenSkiMap](https://openskimap.org), ODbL
- Gelände: enthält veränderte Daten von Copernicus DEM GLO-30, © DLR e.V. 2010–2014 und © Airbus Defence and Space GmbH 2014–2018, bereitgestellt unter COPERNICUS durch die Europäische Union und ESA

## Sprachen

Alle Texte stehen in `site/text.js` (Deutsch, Englisch, Französisch, Italienisch). `?lang=en` öffnet die Seite direkt auf Englisch.
