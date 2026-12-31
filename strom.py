import json,re,html,time,urllib.request,urllib.parse,xml.etree.ElementTree as ET
from datetime import datetime,timezone,timedelta
from email.utils import parsedate_to_datetime

def gn(q): return 'https://news.google.com/rss/search?hl=de&gl=DE&ceid=DE:de&q='+urllib.parse.quote(q+' when:7d')
A='https://www.google.de/alerts/feeds/12724497162776706817/'
# Quellen: (Kürzel, Name, Adresse). Hier kannst du ergänzen oder streichen.
FEEDS=[
('KAT','GDACS','https://www.gdacs.org/xml/rss.xml'),
('KAT','USGS','https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.atom'),
('KAT','Alert Flood',A+'15312308323205762434'),
('KAT','Alert Drought',A+'18401609060975927637'),
('KAT','Alert Mudslide',A+'16063901623415651533'),
('KAT','G-Alerts',A+'812004775325056886'),
('STUDIE','Nature Climate Change','https://www.nature.com/nclimate.rss'),
('STUDIE','Phys.org','https://phys.org/rss-feed/earth-news/environment/'),
('PREIS','News',gn('Inflationsrate')),
('PREIS','News',gn('Lebensmittelpreise')),
('KETTE','News',gn('Lieferkette Störung')),
('KETTE','News',gn('Niedrigwasser Schifffahrt')),
('KANAL','Reddit','https://www.reddit.com/r/climate+ClimateNews+Klimawandel+collapse/new/.rss?limit=50'),
]
TELEGRAM=['news_climate25','Disaster_News','GCC_report']
NOW=datetime.now(timezone.utc)

def get(u):
    r=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0 (Klimarechner; privater Feedleser)'})
    return urllib.request.urlopen(r,timeout=25).read()

def reddit(u):
    # eine gemeinsame Abfrage statt vier; bei Sperre zweiter Versuch über old.reddit.com
    try: data=get(u)
    except Exception:
        time.sleep(20); data=get(u.replace('www.','old.'))
    return parse(data)

def clean(t): return ' '.join(html.unescape(re.sub(r'<[^>]+>',' ',html.unescape(t or ''))).split())[:220]

def date(t):
    if not t: return None
    try: d=datetime.fromisoformat(t.strip().replace('Z','+00:00'))
    except ValueError:
        try: d=parsedate_to_datetime(t)
        except Exception: return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

def parse(data):
    for e in ET.fromstring(data).iter():
        if e.tag.split('}')[-1] not in ('item','entry'): continue
        f={}
        for c in e:
            n=c.tag.split('}')[-1]
            if n=='link': f.setdefault('link',c.get('href') or (c.text or '').strip())
            else: f.setdefault(n,c.text)
        yield clean(f.get('title')),f.get('link'),date(f.get('pubDate') or f.get('published') or f.get('updated') or f.get('date'))

def telegram(name):
    page=get('https://t.me/s/'+name).decode('utf-8','replace')
    for m in page.split('data-post="')[1:]:
        post=m.split('"')[0]
        t=re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>',m,re.S)
        d=re.search(r'datetime="([^"]+)"',m)
        if t and d: yield clean(t.group(1)),'https://t.me/'+post,date(d.group(1))

# ---- Lagezeile und Wochenbilanz ----
def csv_rows(u):
    return [[c.strip() for c in z.split(',')] for z in get(u).decode('utf-8','replace').splitlines() if z[:1].isdigit() or z[:2].strip().isdigit()]

def vorjahr(reihe):
    d,v=reihe[-1]; ziel=d-timedelta(days=365)
    alt=min(reihe,key=lambda r:abs(r[0]-ziel))
    return d,v,(v-alt[1] if abs((alt[0]-ziel).days)<=5 else None)

def tag(j,m,t): return datetime(int(j),int(m),int(t))

def co2():
    r=csv_rows('https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_trend_gl.csv')
    return vorjahr([(tag(*z[:3]),float(z[3])) for z in r])

def temp():
    r=csv_rows('https://sites.ecmwf.int/data/climatepulse/data/series/era5_daily_series_2t_global.csv')
    roh=[(datetime.fromisoformat(z[0]),float(z[3])) for z in r]
    # 30-Tage-Mittel, damit einzelne Tage nicht täuschen
    return vorjahr([(roh[i][0],sum(x[1] for x in roh[i-29:i+1])/30) for i in range(max(29,len(roh)-450),len(roh))])

def eis():
    r=csv_rows('https://noaadata.apps.nsidc.org/NOAA/G02135/north/daily/data/N_seaice_extent_daily_v4.0.csv')
    return vorjahr([(tag(*z[:3]),float(z[3])) for z in r[-450:]])

def lage(errors):
    out=[]
    for name,fn,stellen,einheit in [('CO2 global',co2,1,' ppm'),('Temp. 30 Tage',temp,2,' °C'),('Arktis-Eis',eis,2,' Mio km²')]:
        try:
            d,v,diff=fn(); fmt=lambda x,vz='': format(x,f'{vz}.{stellen}f').replace('.',',')
            out.append({'n':name,'w':fmt(v,'+' if 'Temp' in name else '')+einheit,'v':'' if diff is None else fmt(diff,'+'),'d':d.strftime('%d.%m.')})
        except Exception as ex: errors.append(f'{name}: {type(ex).__name__}')
    return out

def woche(errors):
    # zählt Ereignisse (GDACS-Nummer), nicht Schlagzeilen
    try:
        ev={}
        for e in ET.fromstring(get('https://www.gdacs.org/xml/rss_7d.xml')).iter('item'):
            f={c.tag.split('}')[-1]:(c.text or '').strip() for c in e}
            if f.get('eventtype') in ('FL','TC','WF','DR') and f.get('eventid'):
                ev[f['eventtype'],f['eventid']]=(f.get('alertlevel',''),f.get('country',''))
        if not ev: raise ValueError
        arten={}; laender={}
        for (art,_),(stufe,land) in ev.items():
            a=arten.setdefault(art,[0,0]); a[0]+=1; a[1]+=stufe in ('Orange','Red')
            for l in {x.strip() for x in land.split(',') if x.strip()}: laender[l]=laender.get(l,0)+1
        return {'arten':arten,'laender':sorted(laender.items(),key=lambda x:-x[1])[:3]}
    except Exception as ex:
        errors.append(f'Wochenbilanz: {type(ex).__name__}'); return None

def main():
    items,errors,seen=[],[],set()
    jobs=[(k,n,lambda u=u,n=n:reddit(u) if n=='Reddit' else parse(get(u))) for k,n,u in FEEDS]+[('KANAL',c,lambda c=c:telegram(c)) for c in TELEGRAM]
    for kind,name,job in jobs:
        try:
            alle=[x for x in job() if x[0] and x[1] and x[1].startswith('http') and x[2]]
            tage=30 if kind=='STUDIE' else 7  # Fachjournale erscheinen seltener
            got=[x for x in alle if timedelta(days=-2)<NOW-x[2]<timedelta(days=tage)]
            if not alle: errors.append(name+': nicht lesbar')
            elif not got: errors.append(name+': nichts Neues')
            for title,link,d in sorted(got,key=lambda x:x[2],reverse=True)[:30 if name=='Reddit' else 12]:
                if title.lower() not in seen:
                    seen.add(title.lower())
                    sub=re.search(r'reddit\.com/(r/\w+)',link)
                    items.append({'t':d.isoformat(),'k':kind,'q':sub.group(1) if sub else name,'x':title,'u':link})
        except Exception as ex:
            errors.append(f'{name}: {type(ex).__name__} {getattr(ex,"code","")}'.strip())
    items.sort(key=lambda i:datetime.fromisoformat(i['t']),reverse=True)
    l,w=lage(errors),woche(errors)
    json.dump({'lage':l,'woche':w,'stand':NOW.isoformat(),'fehler':errors,'meldungen':items[:200]},open('feed.json','w'),ensure_ascii=False)
    print(len(items),'Meldungen;',errors)

if __name__=='__main__': main()
