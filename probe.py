import json,urllib.request as u,collections,time
def get(x):
    r=u.Request(x,headers={'User-Agent':'alpenschnee (GitHub Actions)'});t=time.time()
    with u.urlopen(r,timeout=600) as f: b=f.read();print(x,len(b)/1e6,'MB',round(time.time()-t),'s',f.headers.get('last-modified'));return json.loads(b)
B='https://tiles.openskimap.org/geojson/'
a=get(B+'ski_areas.geojson')['features'];print(len(a));print(json.dumps(a[0],ensure_ascii=False)[:3500])
def pt(g):
    c=g['coordinates']
    while isinstance(c[0],list): c=c[0]
    return c
al=[f for f in a if 5.5<pt(f['geometry'])[0]<16.4 and 43.6<pt(f['geometry'])[1]<48]
P=[f['properties'] for f in al];print('Alpenkasten',len(al),collections.Counter(p.get('status') for p in P),collections.Counter(tuple(p.get('activities') or []) for p in P),collections.Counter(f['geometry']['type'] for f in al))
z=[f for f in al if f['properties'].get('name') and 'Tirol' in json.dumps(f['properties'].get('places') or f['properties'].get('location') or '')][:2]
for f in z: f['geometry']={'type':f['geometry']['type'],'pt':pt(f['geometry'])};print(json.dumps(f,ensure_ascii=False)[:3500])
def km(p): 
    s=(p.get('statistics') or {}).get('runs',{}).get('byActivity',{}).get('downhill',{}).get('byDifficulty',{});return sum(x.get('lengthInKm',0) for x in s.values())
P=[p for p in P if 'downhill' in (p.get('activities') or [])];P.sort(key=km,reverse=True);print(len(P));print([(p.get('name'),round(km(p)),p.get('status'),(p['statistics']['lifts'].get('minElevation'),p['statistics']['lifts'].get('maxElevation'))) for p in P[:45]])
print('ohne Namen',sum(not p.get('name') for p in P),'km>0',sum(km(p)>0 for p in P),'>1',sum(km(p)>1 for p in P),'>5',sum(km(p)>5 for p in P))
l=get(B+'lifts.geojson')['features'];print(len(l));f=next(x for x in l if x['properties'].get('skiAreas'));print(json.dumps(f,ensure_ascii=False)[:2500]);print(collections.Counter(x['properties'].get('status') for x in l),collections.Counter(x['geometry']['type'] for x in l))
