#!/usr/bin/env python3
"""Genera únicamente metadatos de Rey Pelis; no almacena medios ni sesiones."""
from __future__ import annotations
import argparse
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

BASE='https://reypelis.net/'
KINDS={'movie':('cartelera-peliculas','pelicula','peliculas.json'), 'serie':('cartelera-series','serie','series.json')}
MAX_BYTES=3*1024*1024
MAX_PAGES=1600

def page_url(url, kind):
    try:
        u=urlsplit(url)
        path=u.path.strip('/').split('/')
        return (u.scheme=='https' and u.hostname=='reypelis.net' and u.port in (None,443)
                and not u.username and not u.password and not u.query and not u.fragment
                and len(path)==2 and path[0]==KINDS[kind][1]
                and bool(re.fullmatch(r'[A-Za-z0-9-]{1,220}',path[1])))
    except (TypeError,ValueError,KeyError): return False

def image_url(value):
    try:
        u=urlsplit(urljoin(BASE,value))
        if u.scheme=='https' and u.hostname=='image.tmdb.org' and u.port in (None,443) and not u.username and not u.password and not u.query and not u.fragment:
            return u.geturl()
    except (TypeError,ValueError):pass
    return ''

class Listing(HTMLParser):
    def __init__(self,kind):
        super().__init__(convert_charrefs=True);self.kind=kind;self.card=None;self.depth=0
        self.field=None;self.field_depth=0;self.nav=0;self.nav_anchor=None;self.nav_depth=0;self.next=None;self.max_page=1;self.rows=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs);cls=set((d.get('class') or '').split());void=tag in ('img','br','input','source','meta','link','hr')
        if tag=='article' and 'post' in cls and self.card is None:
            self.card={'title':[],'year':[],'vote':[],'image':'','url':''};self.depth=1
        elif self.card is not None and not void:self.depth+=1
        if self.card is not None:
            if tag=='h2' and 'entry-title' in cls:self.field='title';self.field_depth=self.depth
            if tag=='span' and 'year' in cls:self.field='year';self.field_depth=self.depth
            if tag=='span' and 'vote' in cls:self.field='vote';self.field_depth=self.depth
            if tag=='img' and not self.card['image']:self.card['image']=image_url(d.get('data-src') or d.get('src') or '')
            if tag=='a' and 'lnk-blk' in cls:self.card['url']=urljoin(BASE,d.get('href') or '')
        if tag=='div' and 'nav-links' in cls:self.nav=1
        elif self.nav and not void:self.nav+=1
        if self.nav and tag=='a':self.nav_anchor={'href':d.get('href') or '', 'text':[]};self.nav_depth=self.nav
    def handle_startendtag(self,tag,attrs):
        if tag in ('img','br','input','source','meta','link','hr'):
            self.handle_starttag(tag,attrs)
        else:
            self.handle_starttag(tag,attrs);self.handle_endtag(tag)
    def handle_data(self,data):
        if self.card is not None and self.field:self.card[self.field].append(data)
        if self.nav_anchor is not None:self.nav_anchor['text'].append(data)
    def handle_endtag(self,tag):
        if self.nav_anchor is not None and tag=='a' and self.nav==self.nav_depth:
            label=' '.join(''.join(self.nav_anchor['text']).split()).upper()
            if label.isdigit():self.max_page=max(self.max_page,int(label))
            if label in ('SIGUIENTE','NEXT','»','›'):self.next=urljoin(BASE,self.nav_anchor['href'])
            self.nav_anchor=None
        if self.nav:self.nav-=1
        if self.card is not None:
            if self.field and self.depth==self.field_depth:self.field=None
            if tag=='article' and self.depth==1:
                c=self.card;title=' '.join(''.join(c['title']).split());y=''.join(c['year']).strip();v=' '.join(c['vote']).strip()
                m=re.search(r'\b(\d+(?:\.\d+)?)\b',v)
                rating=float(m.group(1)) if m and 0<=float(m.group(1))<=10 else None
                year=int(y) if y.isdigit() and 1888<=int(y)<=2200 else None
                if title and len(title)<=300 and page_url(c['url'],self.kind):
                    self.rows.append({'titulo':title,'url':c['url'],'imagen':c['image'],'anio':year,'puntuacion':rating})
                self.card=None;self.depth=0;self.field=None
            else:self.depth-=1

class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl)
        if u.scheme!='https' or u.hostname!='reypelis.net' or u.port not in (None,443) or u.username or u.password:
            raise ValueError('Redirección no admitida')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(url):
    req=Request(url,headers={'User-Agent':'ReyPelisCatalog/1.0','Accept':'text/html'})
    for attempt in range(3):
        try:
            with build_opener(Redirect()).open(req,timeout=30) as r:data=r.read(MAX_BYTES+1)
            if len(data)>MAX_BYTES:raise ValueError('Respuesta demasiado grande')
            return data.decode('utf-8','replace')
        except (HTTPError,URLError,TimeoutError) as e:
            if isinstance(e,HTTPError) and e.code not in (500,502,503,504):raise
            if attempt==2:raise
            time.sleep(3*(attempt+1))

def previous_file(folder,kind):
    try:
        obj=json.loads((folder/KINDS[kind][2]).read_text(encoding='utf8'))
        if obj.get('version')!=1 or obj.get('tipo')!=kind or not isinstance(obj.get('items'),list) or not obj['items']:return None
        out=[];seen=set()
        for r in obj['items']:
            if not isinstance(r,dict) or not isinstance(r.get('titulo'),str):return None
            t=r['titulo'].strip();u=r.get('url','');im=r.get('imagen','');y=r.get('anio');v=r.get('puntuacion')
            if not t or len(t)>300 or not page_url(u,kind) or u in seen or not isinstance(im,str) or (im and image_url(im)!=im):return None
            if y is not None and (type(y)!=int or not 1888<=y<=2200):return None
            if v is not None and (isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=10):return None
            seen.add(u);out.append({'titulo':t,'url':u,'imagen':im,'anio':y,'puntuacion':v})
        return out
    except (OSError,ValueError,TypeError,KeyError):return None

def collect(kind, previous=None, full=False, get=fetch, delay=1.0, sleep=time.sleep, incremental_pages=10):
    root=KINDS[kind][0];full=full or not previous;results=[];seen=set();fingerprints=set();number=1;last=1;finished=False
    while number<=MAX_PAGES:
        url=urljoin(BASE,root+'/') if number==1 else urljoin(BASE,f'{root}/page/{number}/')
        p=Listing(kind);p.feed(get(url));p.close()
        if not p.rows:raise ValueError(f'No se reconocieron tarjetas en {root}, página {number}')
        if number==1:last=p.max_page
        print(f'{root}: página {number} de {last}',flush=True)
        signature=tuple(x['url'] for x in p.rows)
        if signature in fingerprints:raise ValueError(f'Página repetida en {root}')
        fingerprints.add(signature)
        for row in p.rows:
            if row['url'] not in seen:seen.add(row['url']);results.append(row)
        if not p.next:
            if number<last:raise ValueError(f'Paginación incompleta en {root}')
            finished=True;break
        u=urlsplit(p.next)
        if u.scheme!='https' or u.hostname!='reypelis.net' or u.port not in (None,443) or u.query or u.fragment or u.path!=f'/{root}/page/{number+1}/':raise ValueError(f'Paginación no reconocida en {root}')
        if not full and number>=incremental_pages:break
        number+=1
        if delay:sleep(delay)
    if number>MAX_PAGES:raise ValueError(f'Límite de páginas excedido en {root}')
    if full and (not finished or (last>1 and len(results)<last*12)):raise ValueError(f'Catálogo incompleto en {root}')
    if not full and not finished:
        for row in previous:
            if row['url'] not in seen:seen.add(row['url']);results.append(row)
    return {'version':1,'tipo':kind,'items':results}

def write_catalogs(destination,prior,full=False,get=fetch,sleep=time.sleep,delay=1.0):
    docs={KINDS[k][2]:collect(k,previous_file(prior,k),full,get,sleep=sleep,delay=delay) for k in KINDS}
    destination.mkdir(parents=True,exist_ok=True);files=[]
    try:
        for name,doc in docs.items():
            with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=destination,delete=False) as f:
                json.dump(doc,f,ensure_ascii=False,separators=(',',':'),allow_nan=False);f.write('\n');files.append((Path(f.name),destination/name))
        for a,b in files:os.replace(a,b)
    finally:
        for a,_ in files:a.unlink(missing_ok=True)
    return {n:len(d['items']) for n,d in docs.items()}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--destino',type=Path,default=Path('catalogos'));p.add_argument('--anteriores',type=Path,default=Path('anteriores'));p.add_argument('--completo',action='store_true');p.add_argument('--pausa',type=float,default=1.0);a=p.parse_args()
    if a.pausa<0.5:p.error('La pausa mínima es de 0.5 segundos')
    for n,c in write_catalogs(a.destino,a.anteriores,a.completo,delay=a.pausa).items():print(f'{n}: {c} títulos')
