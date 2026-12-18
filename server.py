#!/usr/bin/env python3
"""Playlist Mood - analiza emociones de una playlist de Spotify vía oEmbed."""
import json, os, re, sqlite3, urllib.request, urllib.parse, hashlib, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB=os.environ.get("APP_DB","mood.db"); PORT=int(os.environ.get("PORT","8000")); HOST=os.environ.get("HOST","0.0.0.0")
ROOT=os.path.dirname(os.path.abspath(__file__)); PUBLIC=os.path.join(ROOT,"public")

TITLE_WORDS={ # senal -> (categoria, peso)
 'amor':('amor',3),'love':('amor',3),'te amo':('amor',3),'baby':('amor',1),'corazón':('amor',2),'corazon':('amor',2),'heart':('amor',2),
 'triste':('triste',3),'sad':('triste',3),'llora':('triste',2),'cry':('triste',2),'lagrimas':('triste',2),'lágrimas':('triste',2),
 'solo':('triste',2),'lonely':('triste',2),'alone':('triste',2),'nostalgia':('triste',2),'extraño':('triste',2),'extrañar':('triste',2),
 'abandono':('triste',3),'perder':('triste',2),'perdida':('triste',2),'muerte':('triste',3),'muere':('triste',3),'death':('triste',3),'dolor':('triste',2),
 'feliz':('feliz',3),'happy':('feliz',3),'alegre':('feliz',3),'sonrisa':('feliz',2),'ok':('feliz',1),'buena':('feliz',1),'suerte':('feliz',1),'bonita':('feliz',1),'bonito':('feliz',1),'chao':('feliz',1),
 'fiesta':('fiesta',3),'party':('fiesta',3),'baile':('fiesta',2),'dance':('fiesta',2),'noche':('fiesta',2),'perreo':('fiesta',2),'reggaeton':('fiesta',2),'dem bow':('fiesta',2),
 'sexo':('fiesta',2),'sex':('fiesta',2),'perrear':('fiesta',2),'bebé':('fiesta',1),
 'enfado':('enojo',3),'ira':('enojo',3),'odio':('enojo',3),'hate':('enojo',3),'loco':('enojo',2),'loca':('enojo',2),'puta':('enojo',2),'mierda':('enojo',2),'fuera':('enojo',2),'vete':('enojo',2),'demonio':('enojo',2),'demon':('enojo',2),'satan':('enojo',2),'infierno':('enojo',2),'hell':('enojo',2),'fuck':('enojo',2),'fucking':('enojo',2),'toxico':('enojo',2),'tóxico':('enojo',2),'malo':('enojo',2),'bad':('enojo',1),'locura':('enojo',2),'rabia':('enojo',3),'angry':('enojo',3),
 'feeling':('pasion',2),'feel':('pasion',1),'pasion':('pasion',3),'pasión':('pasion',3),'hot':('pasion',2),'fuego':('pasion',2),'fire':('pasion',2),'llama':('pasion',2),'quemando':('pasion',2),'besos':('pasion',2),'beso':('pasion',2),'piel':('pasion',2),
 'relax':('relax',2),'cálida':('relax',2),'calm':('relax',2),'peace':('relax',2),'paz':('relax',2),'brisa':('relax',2),'aire':('relax',1),'viento':('relax',1),'mar':('relax',1),'olas':('relax',1),'atardecer':('relax',2),'sol':('relax',1),
 'night':('relax',1),'noche tranquila':('relax',2)
}
EMO_META={
 'feliz':('😊','Alegría','Alegre y luminosa: tu playlist suena a buen humor y energía positiva.'),
 'triste':('😢','Tristeza','Melancólica y emotiva: hay mucho corazón en estas canciones.'),
 'amor':('💖','Amor','Romántica e intensa: el amor es el hilo conductor.'),
 'fiesta':('🎉','Fiesta','Pura energía para bailar: ritmo, noche y descontrol.'),
 'enojo':('😠','Enojo','Rebelde y explosiva: rabia, actitud y desafío.'),
 'pasion':('🔥','Pasión','Caliente y emocional: deseo y entrega en cada tema.'),
 'relax':('🌙','Relax','Tranquila y suave: ideal para desconectar y respirar.'),
 'neutral':('😐','Equilibrada','Un mix variado sin un tono que domine; buena señal de variedad.')
}

def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def init():
    c=db(); c.execute("""CREATE TABLE IF NOT EXISTS playlists(id INTEGER PRIMARY KEY, url TEXT, title TEXT, creator TEXT,
      tracks TEXT, scores TEXT, dominant TEXT, valence REAL, energy REAL, created_at INTEGER)"""); c.commit(); c.close()

def sid(url):
    m=re.search(r'playlist[/:]([A-Za-z0-9]+)',url or '')
    return m.group(1) if m else None

def fetch_meta(pid):
    api=f"https://open.spotify.com/oembed?url={urllib.parse.quote('https://open.spotify.com/playlist/'+pid)}"
    req=urllib.request.Request(api, headers={'User-Agent':'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=10) as r: return json.loads(r.read())

def _clean_title(n):
    n=re.sub(r'\s*-\s*Remastered( \d{4})?.*$','',n, flags=re.I)
    n=re.sub(r'\s*\(.*?\).*$','',n)
    return n.strip()

def fetch_tracks(pid):
    url=f"https://open.spotify.com/embed/playlist/{pid}"
    req=urllib.request.Request(url, headers={'User-Agent':'Mozilla/5.0'})
    html=urllib.request.urlopen(req, timeout=20).read().decode('utf-8','ignore')
    tracks=[]; seen=set()
    items=re.findall(r'"name"\s*:\s*"((?:[^"\\]|\\.)*)"\s*,\s*"uri"\s*:\s*"spotify:(?:track|local):', html)
    if not items:
        items=re.findall(r'\"uri\":\"spotify:track:[^"]+\".*?\"name\":\"((?:[^"\\]|\\.)*)\"', html)
    for raw in items:
        try: name=json.loads('"'+raw+'"')
        except Exception: continue
        name=_clean_title(name)
        if name and len(name)<=70 and name not in seen:
            seen.add(name); tracks.append(name)
        if len(tracks)>=60: break
    if not tracks:
        for m in re.finditer(r'"name"\s*:\s*"((?:[^"\\]|\\.)*)"', html):
            try: name=json.loads('"'+m.group(1)+'"')
            except Exception: continue
            name=_clean_title(name)
            if name and len(name)<=60 and name not in seen:
                seen.add(name); tracks.append(name)
            if len(tracks)>=60: break
    return tracks[:60]

_lyr_cache={}
def fetch_lyrics(title):
    key=title.lower()
    if key in _lyr_cache: return _lyr_cache[key]
    try:
        q=urllib.parse.quote(title)
        req=urllib.request.Request(f'https://lrclib.net/api/search?q={q}', headers={'User-Agent':'PlaylistMood/1.0 (https://example.com)'})
        data=json.loads(urllib.request.urlopen(req, timeout=8).read())
        txt=''
        for it in data or []:
            if it.get('instrumental'): continue
            txt=(it.get('plainLyrics') or it.get('syncedLyrics') or '')
            if txt:
                # quitar marcas de tiempo LRC si vinieran sincronizadas
                txt=re.sub(r'\[\d{2}:\d{2}(?:\.\d+)?\]','',txt)
                # elegir el mejor match: nombre (trackName) similar al buscado
                if it.get('trackName','').lower() in title.lower() or title.lower() in it.get('trackName','').lower():
                    break
        txt=txt.strip()
    except Exception:
        txt=''
    _lyr_cache[key]=txt
    time.sleep(0.35)
    return txt

def score_text(text, weight=1.0):
    out={k:0.0 for k in EMO_META}
    if not text: return out
    low=' '+text.lower()+' '
    # contar lineas distintas: el coro repetido no debe dominar
    lines={}
    for ln in low.splitlines():
        ln=ln.strip()
        if ln: lines[ln]=1
    uniq=' '+' '.join(lines.keys())+' '
    for w,(cat,wt) in TITLE_WORDS.items():
        c=uniq.count(w)
        if c: out[cat]+=wt*weight*min(c,3)
    return out

def analyze(tracks, lyrics_map=None):
    scores={k:0.0 for k in EMO_META}
    for t in tracks:
        part=score_text(t, 2.0)
        for k in scores: scores[k]+=part[k]
    with_lyrics=0
    if lyrics_map:
        for t,txt in lyrics_map.items():
            if txt: with_lyrics+=1
            part=score_text(txt[:4000], 1.0)
            for k in scores: scores[k]+=part[k]
    total=sum(scores.values()) or 1.0
    # suavizado: ninguna categoria puede dominar por artefacto de 1 palabra
    dominant=max(scores, key=scores.get) if max(scores.values())>0 else 'neutral'
    valence=EMO_META.get(dominant,EMO_META['neutral'])
    # energia: fiesta/pasion/enojo suben; relax baja
    energy=(scores['fiesta']*1.0+scores['pasion']*0.8+scores['enojo']*0.7+scores['feliz']*0.6)/(total)
    energy=max(0.0,min(1.0,0.35+energy))
    factors=[]
    for cat in EMO_META:
        if scores[cat]>0:
            factors.append((cat, round(scores[cat]/total*100)))
    factors.sort(key=lambda x:-x[1])
    return {'scores':{k:round(v,1) for k,v in scores.items()}, 'dominant':dominant, 'energy':round(energy,2), 'factors':factors[:4], 'lyrics_found': (with_lyrics if lyrics_map else 0)}

class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send_json(self,code,obj):
        b=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(code)
        self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def body(self):
        n=int(self.headers.get('Content-Length') or 0)
        if n>100000: raise ValueError()
        raw=self.rfile.read(n) if n else b'{}'
        return json.loads(raw.decode() or '{}')
    def do_GET(self): self.route()
    def do_POST(self): self.route()
    def route(self):
        path=urllib.parse.urlparse(self.path).path
        try:
            if path.startswith('/api/'): return self.api(path)
            return self.static(path)
        except Exception as e:
            return self.send_json(500,{'error':str(e) if False else 'Error interno del servidor.'})
    def static(self,path):
        if path in('/','/index.html') or path.startswith('/p/') or path=='/app':
            f=os.path.join(PUBLIC,'index.html')
        else:
            f=os.path.normpath(os.path.join(PUBLIC,path.lstrip('/')))
            if not f.startswith(PUBLIC) or not os.path.isfile(f): f=os.path.join(PUBLIC,'index.html')
        data=open(f,'rb').read(); self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8' if f.endswith('.html') else 'application/octet-stream')
        self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
    def api(self,path):
        if self.command=='POST' and path=='/api/playlist':
            d=self.body(); url=(d.get('url') or '').strip()
            pid=sid(url)
            if not pid: return self.send_json(400,{'error':'Pega un enlace válido de playlist de Spotify.'})
            try:
                meta=fetch_meta(pid)
            except Exception:
                return self.send_json(400,{'error':'No pude leer esa playlist. Revisa que el enlace sea público y de Spotify.'})
            try:
                tracks=fetch_tracks(pid)
            except Exception:
                tracks=[]
            if not tracks:
                return self.send_json(422,{'error':'No encontré canciones en esa playlist desde el enlace público. Puede que Spotify no las exponga sin iniciar sesión.'})
            title=meta.get('title','Playlist') or 'Playlist'
            author=(meta.get('author_name') or '').strip()
            lyrics_map={}
            for t in tracks[:15]:
                lyrics_map[t]=fetch_lyrics(t)
            a=analyze(tracks, lyrics_map)
            c=db(); cur=c.execute("INSERT INTO playlists(url,title,creator,tracks,scores,dominant,valence,energy,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (url,title,author,json.dumps(tracks,ensure_ascii=False),json.dumps(a['scores']),a['dominant'],a['energy'],a.get('valence',0),int(time.time())))
            c.commit(); pid_row=cur.lastrowid; c.close()
            emoji,ename,edesc=EMO_META.get(a['dominant'],EMO_META['neutral'])
            return self.send_json(201,{'id':pid_row,'title':title,'creator':author,'tracks':tracks,'dominant':a['dominant'],'energy':a['energy'],'factors':a['factors'],'lyrics_found':a.get('lyrics_found',0),'meta':{'emoji':emoji,'name':ename,'desc':edesc},'scores':a['scores']})
        if self.command=='GET' and path.startswith('/api/playlist/'):
            try: pid=int(path.split('/')[-1])
            except: return self.send_json(400,{'error':'ID inválido.'})
            c=db(); r=c.execute("SELECT * FROM playlists WHERE id=?",(pid,)).fetchone(); c.close()
            if not r: return self.send_json(404,{'error':'No encontrado.'})
            d=dict(r); d['tracks']=json.loads(d['tracks']); d['scores']=json.loads(d['scores'])
            emoji,ename,edesc=EMO_META.get(d['dominant'],EMO_META['neutral'])
            d['meta']={'emoji':emoji,'name':ename,'desc':edesc}
            # factores
            tot=sum(d['scores'].values()) or 1
            d['factors']=sorted([(k,round(v/tot*100)) for k,v in d['scores'].items() if v>0], key=lambda x:-x[1])[:4]
            return self.send_json(200,d)
        return self.send_json(404,{'error':'Ruta no encontrada.'})

if __name__=='__main__':
    init(); print(f"Playlist Mood en http://{HOST}:{PORT}"); ThreadingHTTPServer((HOST,PORT),H).serve_forever()
