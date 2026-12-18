"""Independent local editor. Every writable path is relative to THIS application."""
import argparse,base64,hashlib,io,json,mimetypes,secrets,sqlite3,threading,time,zipfile
from contextlib import contextmanager
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse,unquote

ROOT=Path(__file__).resolve().parent
TOKEN=secrets.token_urlsafe(32)
LOCK=threading.Lock()
MAX_BODY=50*1024*1024

def validate(doc):
    if not isinstance(doc,dict) or doc.get('schema')!=1:raise ValueError('Formato de projeto inválido.')
    if not isinstance(doc.get('layers'),list) or not isinstance(doc.get('features'),list):raise ValueError('Camadas/objetos ausentes.')
    if len(doc['features'])>30000:raise ValueError('Limite de 30.000 objetos por projeto.')
    if doc.get('width')!=1811 or doc.get('height')!=1376:raise ValueError('A referência espacial deste projeto deve ser preservada.')
    expected={'projection':'EPSG:3857','zoom':20,'tileLeft':398645,'tileTop':592825,'sourceWidth':6400,'sourceHeight':4864}
    if any(doc.get('georef',{}).get(k)!=v for k,v in expected.items()):raise ValueError('Referência espacial incompatível.')
    ids=[l.get('id') for l in doc['layers']]
    if len(set(ids))!=len(ids) or not all(isinstance(i,str) for i in ids):raise ValueError('Identificadores de camada inválidos.')
    byid={l['id']:l for l in doc['layers']}
    for l in doc['layers']:
        seen=set();p=l
        while p:
            if p['id'] in seen:raise ValueError('Ciclo na árvore de camadas.')
            seen.add(p['id']);parent=p.get('parent')
            if parent and parent not in byid:raise ValueError('Camada pai inexistente.')
            p=byid.get(parent)
    fids=set()
    for f in doc['features']:
        if f.get('id') in fids or not isinstance(f.get('id'),str) or f.get('layer') not in ids:raise ValueError('Identificador ou camada de objeto inválido.')
        fids.add(f['id'])
        def coordinate(p):
            if not isinstance(p,list) or len(p)!=2 or not all(isinstance(v,(int,float)) and abs(v)<1e6 for v in p):raise ValueError('Coordenada inválida.')
        typ=f.get('type')
        if typ=='tree':
            coordinate(f.get('center'))
            if not isinstance(f.get('radius'),(int,float)) or not 0<f['radius']<10000:raise ValueError('Raio inválido.')
        elif typ in ['line','curve']:
            ps=f.get('points',[])
            if len(ps)<2 or (typ=='curve' and len(ps)!=3):raise ValueError('Linha/curva inválida.')
            for p in ps:coordinate(p)
        elif typ=='polygon':
            polys=f.get('polygons') or [f.get('rings',[])]
            if not polys or any(not p for p in polys):raise ValueError('Polígono vazio.')
            for poly in polys:
                for ring in poly:
                    if len(ring)<3:raise ValueError('Contorno precisa de três vértices.')
                    for p in ring:coordinate(p)
        else:raise ValueError('Tipo de objeto desconhecido.')
    for r in doc.get('references',[]):
        if r.get('url') not in ['/assets/ortofoto-2019.png','/assets/fotomosaico.webp','/assets/referencia-sem-carros.png']:raise ValueError('Referência externa não permitida.')
    json.dumps(doc,allow_nan=False)
    return doc

class Store:
    def __init__(self,path,initial):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.execute('CREATE TABLE IF NOT EXISTS versions (rev INTEGER PRIMARY KEY, stamp TEXT, label TEXT, operation TEXT UNIQUE, document TEXT)')
            if not c.execute('SELECT 1 FROM versions LIMIT 1').fetchone():
                doc=validate(json.loads(Path(initial).read_text(encoding='utf8')))
                c.execute('INSERT INTO versions VALUES(1,?,?,?,?)',(self.now(),'Desenho inicial','initial',json.dumps(doc,ensure_ascii=False)))
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=15)
        try:
            c.execute('PRAGMA synchronous=FULL')
            with c:yield c
        finally:c.close()
    @staticmethod
    def now():return time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
    def read(self,rev=None):
        with self.connect() as c:
            r=c.execute('SELECT rev,stamp,document FROM versions WHERE rev=?',(rev,)).fetchone() if rev else c.execute('SELECT rev,stamp,document FROM versions ORDER BY rev DESC LIMIT 1').fetchone()
        if not r:raise ValueError('Versão inexistente.')
        return {'revision':r[0],'savedAt':r[1],'document':json.loads(r[2])}
    def save(self,doc,expected,label,op):
        validate(doc)
        with LOCK,self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            prior=c.execute('SELECT rev FROM versions WHERE operation=?',(op,)).fetchone()
            if prior:return self.read(prior[0])
            rev=c.execute('SELECT MAX(rev) FROM versions').fetchone()[0]
            if expected!=rev:raise RuntimeError('O projeto mudou em outra janela. Sua versão foi preservada no navegador; exporte-a antes de recarregar.')
            c.execute('INSERT INTO versions VALUES(?,?,?,?,?)',(rev+1,self.now(),str(label)[:150],op,json.dumps(doc,ensure_ascii=False,allow_nan=False)))
        return self.read(rev+1)
    def history(self):
        with self.connect() as c:return [dict(zip(['revision','at','label'],r)) for r in c.execute('SELECT rev,stamp,label FROM versions ORDER BY rev DESC LIMIT 100')]
    def backup(self):
        directory=self.path.parent/'backups';directory.mkdir(exist_ok=True)
        target=directory/(time.strftime('%Y%m%dT%H%M%S',time.gmtime())+'-'+secrets.token_hex(3)+'.sqlite3')
        dest=sqlite3.connect(target)
        try:
            with LOCK,self.connect() as source:source.backup(dest)
            if dest.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('Verificação do backup falhou.')
        finally:dest.close()
        return target

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def host_ok(self):
        host=self.headers.get('Host','')
        return host in [f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}']
    def reply(self,status,data,content_type='application/json',filename=None):
        data=json.dumps(data,ensure_ascii=False).encode() if isinstance(data,(dict,list)) else data
        self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(data)));self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store' if content_type=='application/json' else 'no-cache')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'")
        if filename:self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if not self.host_ok():return self.reply(403,{'error':'Host não autorizado.'})
        path=unquote(urlparse(self.path).path)
        try:
            if path=='/api/project':return self.reply(200,{**self.server.store.read(),'token':TOKEN,'application':'atelie-gragoata','root':str(ROOT)})
            if path=='/api/history':return self.reply(200,self.server.store.history())
            if path.startswith('/api/version/'):return self.reply(200,self.server.store.read(int(path.rsplit('/',1)[1])))
            if path=='/api/portable':
                buf=io.BytesIO()
                snapshot=self.server.store.backup()
                with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
                    state=self.server.store.read();z.writestr('projeto.json',json.dumps(state['document'],ensure_ascii=False));z.writestr('historico.json',json.dumps(self.server.store.history(),ensure_ascii=False))
                    z.write(snapshot,'historico-completo.sqlite3')
                    for f in (ROOT/'assets').iterdir():
                        if f.is_file():z.write(f,'assets/'+f.name)
                return self.reply(200,buf.getvalue(),'application/zip','atelie-projeto-portatil.zip')
            rel=path.lstrip('/') or 'index.html'
            base=ROOT/'assets' if rel.startswith('assets/') else ROOT/'web'
            if rel.startswith('assets/'):rel=rel[7:]
            f=(base/rel).resolve()
            if not f.is_relative_to(base.resolve()) or not f.is_file():return self.reply(404,{'error':'Arquivo não encontrado.'})
            return self.reply(200,f.read_bytes(),mimetypes.guess_type(f.name)[0] or 'application/octet-stream')
        except Exception as e:return self.reply(400,{'error':str(e)})
    def do_POST(self):
        if not self.host_ok() or self.headers.get('X-Atelie-Token')!=TOKEN:return self.reply(403,{'error':'Sessão inválida.'})
        origin=self.headers.get('Origin')
        if origin and origin not in [f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}']:return self.reply(403,{'error':'Origem inválida.'})
        try:
            length=int(self.headers.get('Content-Length',0))
            if not 0<length<=MAX_BODY:return self.reply(413,{'error':'Arquivo excede o limite de 50 MB.'})
            data=json.loads(self.rfile.read(length))
            if self.path=='/api/save':return self.reply(200,self.server.store.save(data['document'],data['revision'],data.get('label','Edição'),data['operation']))
            if self.path=='/api/backup':return self.reply(200,{'backup':self.server.store.backup().name,'verified':True})
            if self.path=='/api/background':
                png=base64.b64decode(data['png'].split(',')[-1],validate=True)
                if not png.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Imagem PNG inválida.')
                meta=data['manifest'];buf=io.BytesIO()
                with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
                    z.writestr('mapa-artistico.png',png);z.writestr('georreferencia.json',json.dumps(meta,ensure_ascii=False,indent=2));z.writestr('mapa-artistico.pgw','\n'.join(str(v) for v in meta['worldFile']));z.writestr('LEIA-ME.txt','Imagem em EPSG:3857. Limites e transformação em georreferencia.json. Nenhuma aplicação externa foi modificada. A importação é uma ação separada.\n')
                return self.reply(200,buf.getvalue(),'application/zip','fundo-artistico-georreferenciado.zip')
            return self.reply(404,{'error':'Operação inexistente.'})
        except RuntimeError as e:return self.reply(409,{'error':str(e)})
        except Exception as e:return self.reply(400,{'error':str(e)})

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8877);parser.add_argument('--data',type=Path,default=ROOT/'data');args=parser.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler);server.store=Store(args.data/'atelie.sqlite3',ROOT/'data/initial.json')
    server.store.backup()
    def backup_loop():
        while True:
            time.sleep(1800)
            try:server.store.backup()
            except Exception as e:print('Falha no backup automático:',e,flush=True)
    threading.Thread(target=backup_loop,daemon=True).start()
    print(f'Ateliê independente: http://127.0.0.1:{args.port}',flush=True);server.serve_forever()
