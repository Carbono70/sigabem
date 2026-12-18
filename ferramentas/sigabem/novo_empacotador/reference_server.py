"""Air-gapped static local reference of the existing production app version."""
import argparse,json,re,sys,mimetypes,secrets
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,unquote
if __package__ in (None,''):sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from novo_empacotador.consumer_targets import REFERENCE
from novo_empacotador.consumer_testing import file_sha
from novo_empacotador.config import digest

def make_server(port=8787):
    report=json.loads((REFERENCE/'.lovable/pwa-output.json').read_text(encoding='utf-8'));root=(REFERENCE/report['publicDir']).resolve()
    if not root.is_relative_to(REFERENCE.resolve()) or not report['precacheCount']:raise ValueError('Build inválido')
    names=set(report['requiredFiles'])|{'sw.js'}
    if len(names)>1000:raise ValueError('Inventário acima do limite')
    for name in names:
        if not (root/name).resolve().is_relative_to(root):raise ValueError('Arquivo fora do build')
    inventory={name:file_sha(root/name) for name in sorted(names)}
    version=re.search(r'APP_VERSION\s*=\s*"(\d+\.\d+\.\d+)"',(REFERENCE/'src/lib/package/compatibility.ts').read_text(encoding='utf-8'))[1]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            nonce=secrets.token_urlsafe(24)
            if self.headers.get('Host') not in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}:self.send_error(403);return
            path=unquote(urlsplit(self.path).path)
            if path=='/api/reference-health':
                data=json.dumps({'service':'sigabem-production-reference-local','local_only':True,'version':version,'build_sha256':digest(inventory),'cloud_connections_allowed':False}).encode();mime='application/json'
            else:
                local=re.fullmatch(r'/(?:|mapa|mapas/(?:selecionar|carregar|repositorio)|preferencias|preferencias-trajeto|percurso|audio|orientacao|pontos|rotas|ajuda|anotacoes(?:/editar)?|rota/[^/]+|repositorio/publicar)/?',path)
                file=(root/(report['shell'] if local else path.lstrip('/'))).resolve()
                if not file.is_relative_to(root):self.send_error(403);return
                try:data=file.read_bytes()
                except OSError:self.send_error(404);return
                mime={'.js':'text/javascript','.css':'text/css','.html':'text/html; charset=utf-8'}.get(file.suffix,mimetypes.guess_type(str(file))[0] or 'application/octet-stream')
                if file.suffix=='.html':data=data.replace(b'<script',b'<script nonce="'+nonce.encode('ascii')+b'"')
            self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store')
            scripts="'nonce-"+nonce+"' 'strict-dynamic'" if mime.startswith('text/html') else "'self'"
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src "+scripts+"; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            if path=='/sw.js':self.send_header('Service-Worker-Allowed','/')
            self.end_headers();self.wfile.write(data)
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)

if __name__=='__main__':
    args=argparse.ArgumentParser();args.add_argument('--port',type=int,default=8787);server=make_server(args.parse_args().port)
    print('Referência local de produção sem conexões Cloud: http://127.0.0.1:'+str(server.server_port),flush=True)
    try:server.serve_forever()
    finally:server.server_close()
