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
    json.dump({'stand':NOW.isoformat(),'fehler':errors,'meldungen':items[:200]},open('feed.json','w'),ensure_ascii=False)
    print(len(items),'Meldungen;',errors)

if __name__=='__main__': main()
