import json,urllib.request as u,gzip,re
def get(x,n=None):
    r=u.Request(x,headers={'User-Agent':'alpenschnee (GitHub Actions)'})
    with u.urlopen(r,timeout=60) as f: b=f.read(n) if n else f.read()
    return gzip.decompress(b) if b[:2]==b'\x1f\x8b' and not n else b
def t(name,f):
    print('\n#####',name)
    try: f()
    except Exception as e: print('FEHLER',repr(e)[:300])
def gj(x):
    def f():
        d=json.loads(get(x));F=d['features'];print(len(F),[k for k in d if k!='features']);print(json.dumps(F[len(F)//2],ensure_ascii=False)[:1500])
        k=[p for p in F if any(a in p['properties'] for a in('HS','Schneehöhe'))];print('mit HS',len(k))
    return f
t('Tirol OGD',gj('https://wiski.tirol.gv.at/lawine/produkte/ogd.geojson'))
t('avalanche.report',gj('https://static.avalanche.report/weather_stations/stations.geojson'))
def bz():
    for b in('https://daten.buergernetz.bz.it/services/meteo/v1','http://daten.buergernetz.bz.it/services/meteo/v1'):
        try:
            s=json.loads(get(b+'/sensors'));print(b,type(s),len(s),s[0] if isinstance(s,list) else str(s)[:300]);h=[x for x in s if x.get('TYPE')=='HS'];print('HS',len(h),h[:3])
            print(str(json.loads(get(b+'/stations')))[:700]);return
        except Exception as e: print(b,repr(e)[:200])
t('Südtirol',bz)
def fr():
    d=json.loads(get('https://www.data.gouv.fr/api/1/datasets/donnees-de-modele-de-simulation-nivologique/'));print(d.get('license'),(d.get('description') or '')[:1500])
    for r in d['resources'][:40]: print(r['title'],r['format'],r.get('filesize'),r['last_modified'],r['url'])
    rs=[r for r in d['resources'] if 'csv' in r['url']]
    rs.sort(key=lambda r:r['last_modified']);x=get(rs[-1]['url']).decode('utf8','replace').splitlines();print(len(x));print('\n'.join(x[:6]));print('\n'.join(x[-6:]))
t('Frankreich Modell',fr)
def frd():
    d=json.loads(get('https://www.data.gouv.fr/api/1/datasets/donnees-climatologiques-de-base-quotidiennes/'))
    for r in d['resources']:
        if re.search(r'(_|dep.*)73\b|_73_|champs',r['title']+r['url']): print(r['title'],r.get('filesize'),r['last_modified'],r['url'])
t('Frankreich Stationen',frd)
def lo():
    s=json.loads(get("https://www.dati.lombardia.it/resource/nf78-nj6b.json?tipologia=Altezza%20Neve&$limit=500"));print(len(s),s[:2]);i=s[0]['idsensore']
    print(get("https://www.dati.lombardia.it/resource/647i-nhxk.json?$order=data%20DESC&$limit=3").decode()[:600])
    ids=','.join("'%s'"%x['idsensore'] for x in s[:60]);print(get("https://www.dati.lombardia.it/resource/647i-nhxk.json?$where=idsensore%20in("+ids.replace("'","%27")+")&$order=data%20DESC&$limit=8").decode()[:900])
t('Lombardei',lo)
def pi():
    for x in('https://utility.arpa.piemonte.it/meteoidro/','https://utility.arpa.piemonte.it/meteoidro/stazione_meteorologica/?format=json','https://utility.arpa.piemonte.it/meteoidro/sensore_meteo/?format=json&id_parametro=HS'):
        try: print(x,get(x).decode()[:900])
        except Exception as e: print(x,repr(e)[:150])
t('Piemont',pi)
def si():
    x=get('https://meteo.arso.gov.si/uploads/probase/www/observ/surface/text/sl/observationAms_si_latest.xml').decode();print(len(x));m=re.search(r'<metData>.*?</metData>',x,re.S);print(m.group(0)[:2500]);print('snow',re.findall(r'<(snow\w*)>([^<]+)<',x)[:20])
t('Slowenien',si)
