import json,urllib.request as u,gzip,re
def get(x,n=None):
    r=u.Request(x,headers={'User-Agent':'alpenschnee (GitHub Actions)'})
    with u.urlopen(r,timeout=60) as f: b=f.read(n) if n else f.read()
    return gzip.decompress(b) if b[:2]==b'\x1f\x8b' and not n else b
def t(name,f):
    print('\n#####',name)
    try: f()
    except Exception as e: print('FEHLER',repr(e)[:300])

import csv,io,collections
def fr():
    B='https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/QUOT/'
    print(get(B+'Q_descriptif_champs_autres-parametres.csv').decode('utf8','replace')[:4200])
    for d in ('73','74','05','38','04','06'):
        x=get(B+f'Q_{d}_latest-2025-2026_autres-parametres.csv.gz').decode('utf8','replace');r=list(csv.DictReader(io.StringIO(x),delimiter=';'))
        if d=='73': print(list(r[0]))
        last=max(q['AAAAMMJJ'] for q in r);k=[c for c in r[0] if 'NEIG' in c and not c.startswith('Q')]
        for c in k:
            z=[q for q in r if q[c].strip()];m=max([q['AAAAMMJJ'] for q in z] or ['-']);n=[q for q in z if q['AAAAMMJJ']>='20261224'];print(d,last,c,'letzter',m,'Stationen seit 24.12.:',len({q['NUM_POSTE'] for q in n}),[(q['NOM_USUEL'],q['ALTI'],q['AAAAMMJJ'],q[c]) for q in n if q['AAAAMMJJ']==m][:6])
t('Frankreich',fr)
def pi():
    d=json.loads(get('https://utility.arpa.piemonte.it/meteoidro/stazione_meteorologica/?format=json'))['results']
    print({k:v for k,v in d[0].items() if k!='sensori_meteo'});print(collections.Counter(s['id_parametro'] for q in d for s in q['sensori_meteo'] if not s['data_fine']))
    for x in ('dati_giornalieri_meteo_latest_date/?format=json','dati_giornalieri_meteo/?format=json&data=2026-12-26','dati_giornalieri_meteo/?format=json&data_min=2026-12-25&data_max=2026-12-26'):
        try: print(x,get('https://utility.arpa.piemonte.it/meteoidro/'+x).decode()[:1200])
        except Exception as e: print(x,repr(e)[:200])
t('Piemont',pi)
def ar():
    F=json.loads(get('https://static.avalanche.report/weather_stations/stations.geojson'))['features'];h=[f for f in F if f['properties'].get('HS') is not None];print(len(h),collections.Counter(f['properties'].get('operator') for f in h),collections.Counter((f['properties'].get('LWD-Region') or '')[:5] for f in h));print(sorted((f['properties']['date'][:13],) for f in h)[:3]);print([(f['properties']['name'],f['geometry']['coordinates'],f['properties']['HS'],f['properties'].get('HSD24')) for f in h[::9]])
t('avalanche.report',ar)
def si():
    x=get('https://meteo.arso.gov.si/uploads/probase/www/observ/surface/text/sl/observationAms_si_latest.xml').decode()
    for m in re.findall(r'<metData>.*?</metData>',x,re.S):
        g=lambda k:(re.search(f'<{k}>([^<]*)<',m) or [0,None])[1]
        if g('snow') is not None: print(g('domain_title'),g('domain_lat'),g('domain_lon'),g('domain_altitude'),g('snow'),g('t'),g('valid_UTC'))
t('Slowenien',si)
