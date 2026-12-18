import argparse
import json
import secrets
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from core import Archive, compare, parse, photo_mime

ROOT=Path(__file__).resolve().parent
class Handler(BaseHTTPRequestHandler):
    def send(self,status,body,kind='application/json; charset=utf-8',attachment=None):
        if not isinstance(body,bytes): body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(body)))
        self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; media-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        if attachment: self.send_header('Content-Disposition','attachment; filename="'+attachment+'"')
        self.end_headers(); self.wfile.write(body)
    def allowed(self): return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def do_GET(self):
        try:
            if not self.allowed(): return self.send(403,{'error':'Host inválido.'})
            u=urlparse(self.path); q=parse_qs(u.query); path=u.path
            if path=='/api/state': return self.send(200,{'app_id':'sigabem-revisor','token':self.server.token,'workspace':str(self.server.workspace)})
            if path=='/api/items': return self.send(200,self.server.archive.list())
            if path=='/api/detail': return self.send(200,self.server.archive.detail(q['key'][0]))
            if path=='/api/media':
                b=self.server.archive.media(q['key'][0],q['path'][0]); kind='audio/wav' if b[8:12]==b'WAVE' else photo_mime(b)
                return self.send(200,b,kind)
            if path=='/api/backup': return self.send(200,self.server.archive.backup(),'application/octet-stream','revisor-backup.sqlite3')
            names={'/':'index.html','/app.js':'app.js','/scheme.js':'scheme.js','/style.css':'style.css'}
            if path in names:
                kind={'/':'text/html','/app.js':'text/javascript','/scheme.js':'text/javascript','/style.css':'text/css'}[path]+'; charset=utf-8'
                return self.send(200,(ROOT/'web'/names[path]).read_bytes(),kind)
            self.send(404,{'error':'Não encontrado.'})
        except (ValueError,KeyError,TypeError) as e: self.send(400,{'error':str(e)})
        except Exception: traceback.print_exc(); self.send(500,{'error':'Falha local. Consulte o log; seus originais permanecem preservados.'})
    def do_POST(self):
        try:
            if not self.allowed() or self.headers.get('X-Revisor-Token')!=self.server.token: return self.send(403,{'error':'Sessão local inválida. Recarregue a página.'})
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=50*1024**2: return self.send(413,{'error':'Limite de 50 MiB por arquivo.'})
            raw=self.rfile.read(n); path=urlparse(self.path).path
            if path=='/api/import': return self.send(200,self.server.archive.import_zip(raw,'arquivo recebido'))
            d=parse(raw)
            if path=='/api/save': self.server.archive.save(d['key'],d['decision']); return self.send(200,{'ok':True})
            if path=='/api/compare': return self.send(200,compare(self.server.archive.detail(d['key']),d['current']))
            if path=='/api/export': return self.send(200,self.server.archive.export(d['keys']),'application/zip','encaminhamentos.zip')
            self.send(404,{'error':'Não encontrado.'})
        except Exception as e:
            if isinstance(e,(ValueError,KeyError,TypeError)): self.send(400,{'error':str(e)})
            else: traceback.print_exc(); self.send(400,{'error':'Arquivo inválido ou operação não concluída. Consulte o log.'})

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--port',type=int,default=8776); p.add_argument('--database',default=str(ROOT/'workspace'/'revisor.sqlite3')); args=p.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler); server.archive=Archive(args.database); server.token=secrets.token_urlsafe(32); server.workspace=Path(args.database).resolve().parent
    print(f'Revisor local: http://127.0.0.1:{args.port}',flush=True); server.serve_forever()
