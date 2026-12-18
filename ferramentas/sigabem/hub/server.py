"""Painel e supervisor local das ferramentas administrativas do Sigabem."""
import argparse
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

HUB = Path(__file__).resolve().parent
ROOT = HUB.parent
RUNTIME = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
STATIC = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css'}
DOCUMENTS = {
    'Documentação técnica atual': [
        ('Sistema e guias de todas as ferramentas', 'output/sistema/index.html'),
        ('Referência integral do código', 'output/sistema/referencia.html'),
        ('Índice de funções classes e tipos', 'output/sistema/simbolos.html'),
    ],
    'Arquitetura': [
        ('Arquitetura da solução v0.3', 'output/arquitetura-solucao-v03/Definicao-da-arquitetura-v0.3.pdf'),
        ('Arquitetura v0.3 · editável', 'output/arquitetura-solucao-v03/Definicao-da-arquitetura-v0.3.docx'),
        ('Arquitetura v0.2', 'output/arquitetura-solucao-v02/Definicao-da-arquitetura-v0.2.pdf'),
        ('Arquitetura v0.1', 'output/arquitetura-solucao-v01/Definicao-da-arquitetura-v0.1.pdf'),
        ('Arquitetura e contrato do Editor', 'ARQUITETURA.txt'),
        ('Projeto Campus Acessível', 'output/campus-acessivel-projeto-v1/Campus-Acessivel-Projeto.pdf'),
    ],
    'Operação local': [
        ('Manual do Hub', 'hub/LEIA-ME.md'),
        ('Manual do Editor', 'LEIA-ME.txt'),
        ('Manual do Empacotador', 'campus_app/LEIA-ME.txt'),
        ('Preparador local', 'campus_app/PROPOSTA-PREPARADOR-LOCAL-v1.txt'),
        ('Manual do Homologador', 'homologador/LEIA-ME.txt'),
        ('Manual do Revisor de anotações', 'revisor/LEIA-ME.txt'),
        ('Contrato de importação das anotações', 'revisor/CONTRATO-IMPORTACAO-v1.txt'),
        ('Proposta do Artista', 'PROJETO-ATELIE-MAPA-ARTISTICO.txt'),
    ],
    'Vistoria e campo': [
        ('Manual das ferramentas táteis', 'video_tatil/LEIA-ME.txt'),
        ('Vistoria tátil', 'VISTORIA-TATIL.txt'),
        ('Unidade móvel · projeto mecânico', 'output/carrinho-v01/PROJETO-MECANICO.txt'),
        ('Unidade móvel · pacote com desenhos', 'output/carrinho-v01/projeto-carrinho-v01.zip'),
        ('Trabalho de campo', 'TRABALHO-DE-CAMPO.txt'),
        ('Contrato de campo', 'CONTRATO-CAMPO-v1.txt'),
        ('Missões e localizadores', 'video_tatil/CONTRATO-MISSOES-v2.txt'),
        ('Contrato tátil · módulo 3', 'video_tatil/CONTRATO-TATIL-MODULO-3.txt'),
        ('Contrato de caminhada', 'video_tatil/CONTRATO-CAMINHADA-v1.txt'),
        ('Relatórios táteis revisados · 07/11', 'output/pdf/vistorias-20261107/index.html'),
        ('Pacote dos relatórios revisados', 'output/pdf/vistorias-20261107.zip'),
        ('Estudo do piso do entorno · 08/11', 'output/piso-entorno-20261108/LEIA-ME.txt'),
        ('Plano piloto de rede tátil', 'output/pdf/piloto-rede-tatil-20261107/plano-piloto-rede-tatil.pdf'),
        ('Contagem local · segmento 260', 'output/pdf/contagem-local-segmento-260.pdf'),
    ],
}
DOC_FILES = {name for group in DOCUMENTS.values() for _, name in group}
REPORT_FILES = {'.html', '.txt', '.json', '.pdf', '.svg', '.png', '.jpg', '.log'}
RUN_ID = re.compile(r'[0-9]{8}-[0-9]{6}-[a-f0-9]{6}')


def url(port, page=''):
    return f'http://127.0.0.1:{port}/{page}'


def get_local(port, route):
    connection = HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        connection.request('GET', route)
        with connection.getresponse() as response:
            if response.status == 200:
                payload = json.loads(response.read(32 * 1024**2))
                return payload if isinstance(payload, dict) else {}
    except (OSError, HTTPException, ValueError):
        pass
    finally:
        connection.close()
    return {}


def port_open(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=.3):
            return True
    except OSError:
        return False


def within(base, relative):
    candidate = (base / relative).resolve()
    return candidate if candidate.is_relative_to(base.resolve()) and candidate.is_file() else None


class Hub:
    def __init__(self, config_path):
        self.config_path = config_path.resolve()
        config = json.loads(config_path.read_text(encoding='utf-8-sig')) if config_path.is_file() else {}

        def resolve(value):
            return (self.config_path.parent / value).resolve()

        artist = resolve(config['artista_tools']) if 'artista_tools' in config else ROOT.parent / 'Atelie do Mapa do Gragoata'
        self.artist = artist
        defaults = dict(editor=ROOT/'data', empacotador=ROOT/'campus_app/preparador/workspace',
                        revisor=ROOT/'revisor/workspace', vistoria=ROOT/'data/video-tatil',
                        homologador=ROOT/'homologador/runs', artista=artist/'data',
                        campo=ROOT/'medidas-campo', logs=ROOT/'data/hub/logs',
                        gemeo=ROOT/'gemeo-digital-demo/dist', documentacao=ROOT/'output')
        self.default_paths = defaults
        subfolders = dict(editor='editor', empacotador='empacotador', revisor='revisor',
                          vistoria='vistoria', homologador='homologador', artista='artista',
                          campo='medidas-campo', logs='hub/logs', gemeo='gemeo', documentacao='documentacao')
        common = resolve(config['data_root']) if config.get('data_root') else None
        overrides = config.get('paths', {})
        self.paths = {key: resolve(overrides[key]) if key in overrides else
                      common / subfolders[key] if common else default
                      for key, default in defaults.items()}

        python = config.get('python', {})
        data = self.paths
        voice_python = ROOT/'campus_app/.venv-audition/Scripts/python.exe'
        venv_hom = ROOT/'homologador/.venv/Scripts/python.exe'
        self.specs = {
            'editor': (8765, ROOT, 'server.py', RUNTIME if RUNTIME.is_file() else Path(sys.executable),
                       ['--data', str(data['editor'])], '/api/health', 'data_path'),
            'galeria': (8792, ROOT, 'gallery_server.py', ROOT.parents[1]/'runtime/envs/vistoria/Scripts/python.exe', ['--data', str(data['editor'])], '/api/gallery/health', 'workspace'),
            'empacotador': (8775, ROOT/'campus_app/preparador', 'server.py', voice_python,
                            ['--workspace', str(data['empacotador'])], '/api/health', 'workspace'),
            'revisor': (8776, ROOT/'revisor', 'server.py', voice_python if voice_python.is_file() else Path(sys.executable),
                        ['--database', str(data['revisor']/'revisor.sqlite3')], '/api/state', 'workspace'),
            'vistoria': (8766, ROOT/'video_tatil', 'tatil/__main__.py', ROOT/'video_tatil/.venv/Scripts/python.exe',
                         ['--data', str(data['vistoria']), '--inbox', str(data['campo'])], '/api/status', 'data_directory'),
            'artista': (8877, artist, 'server.py', RUNTIME if RUNTIME.is_file() else Path(sys.executable),
                        ['--data', str(data['artista'])], '/api/project', None),
            'homologador': (None, ROOT/'homologador', 'run.py', venv_hom if venv_hom.is_file() else Path(sys.executable),
                            ['--runs', str(data['homologador'])], None, None),
        }
        for key, value in python.items():
            port, cwd, script, _, args, route, field = self.specs[key]
            self.specs[key] = port, cwd, script, resolve(value), args, route, field
        self.processes = {}
        self.port_lock = threading.Lock()
        self.port_file = self.paths['logs']/'service-ports.json'
        self.preferred_ports = {key: spec[0] for key, spec in self.specs.items()}
        try:
            saved = json.loads(self.port_file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            saved = {}
        if not isinstance(saved, dict):
            saved = {}
        for key, port in saved.items():
            if key in self.specs and self.preferred_ports[key] and type(port) is int and 1024 <= port <= 65535 and port != 8790:
                self.specs[key] = (port, *self.specs[key][1:])
        self.messages = {}
        self.locks = {key: threading.Lock() for key in self.specs}
        self.token = secrets.token_urlsafe(32)

    def document_path(self, name):
        if name.startswith('output/'):
            return within(self.paths['documentacao'], name.removeprefix('output/'))
        return within(ROOT, name)

    def technical_document(self, name):
        """Serve only generated documentation files explicitly listed in its catalogue."""
        prefix = 'output/sistema/'
        if not name.startswith(prefix):
            return None
        directory = self.paths['documentacao']/'sistema'
        try:
            catalogue = json.loads((directory/'publicados.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        relative = name.removeprefix(prefix)
        if not isinstance(catalogue, list) or relative not in catalogue:
            return None
        return within(directory, relative)

    def report(self):
        directory = self.paths['homologador']
        for marker in (directory/'latest.json', ROOT/'homologador/latest.json'):
            try:
                row = json.loads(marker.read_text(encoding='utf-8'))
                name = Path(row['run']).name
                if RUN_ID.fullmatch(name) and within(directory, f'{name}/report.html'):
                    return {'url': '/reports/' + quote(name) + '/report.html', 'result': row['status']}
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return None

    def status(self, key):
        port, cwd, script, executable, _, route, field = self.specs[key]
        process = self.processes.get(key)
        owned = process is not None and process.poll() is None
        if port and port_open(port):
            reply = get_local(port, route)
            identities = {'galeria': ('app_id', 'sigabem-gallery'), 'empacotador': ('app_id', 'sigabem-preparador'),
                          'revisor': ('app_id', 'sigabem-revisor'),
                          'vistoria': ('app', 'contador-tatil'),
                          'artista': ('application', 'atelie-gragoata')}
            project = reply.get('project')
            if key == 'editor':
                if not reply and not owned:
                    reply = get_local(port, '/api/state')
                    project = reply.get('project')
                matches = reply.get('app_id') == 'sigabem-editor' or (isinstance(project, dict) and bool(project.get('id')))
            else:
                matches = reply.get(identities[key][0]) == identities[key][1]
            message = ''
            if matches and field:
                reported = reply.get(field)
                if isinstance(reported, str) and reported:
                    matches = Path(reported).resolve() == self.paths['editor' if key=='galeria' else key]
                elif key in {'empacotador', 'revisor'} and not owned and self.paths[key] == self.default_paths[key]:
                    message = 'A versão em execução não informa a pasta de dados. Reinicie a ferramenta para verificá-la.'
                else:
                    matches = False
            if matches and key == 'vistoria':
                inbox = reply.get('inbox_directory')
                matches = (Path(inbox).resolve() if inbox else ROOT/'medidas-campo') == self.paths['campo']
            if matches and key == 'artista':
                matches = bool(reply.get('root')) and Path(reply['root']).resolve() == cwd and (
                    owned or self.paths[key] == cwd/'data')
                if matches and not owned:
                    message = 'O Artista foi iniciado fora do Hub. Confira a pasta de dados antes de editar.'
            if matches:
                return {'state': 'ready', 'url': url(port), 'message': message, 'can_stop': owned}
            return {'state': 'occupied', 'message': f'Porta {port} ocupada ou pasta de dados diferente.'}
        if owned:
            return {'state': 'running' if not port else 'starting'}
        if not (cwd/script).is_file():
            return {'state': 'missing', 'message': f'Ferramenta ausente em {cwd}.'}
        if not executable.is_file():
            return {'state': 'missing', 'message': f'Python da ferramenta ausente em {executable}.'}
        if key == 'homologador' and process:
            return {'state': 'idle' if self.report() else 'error',
                    'message': f'Última execução do Hub encerrou com código {process.returncode}.'}
        return {'state': 'error' if key in self.messages else 'idle', 'message': self.messages.get(key, '')}

    def start(self, key):
        with self.locks[key]:
            status = self.status(key)
            if status['state'] not in {'idle', 'error', 'occupied'}:
                return status
            if status['state'] == 'occupied' and self.processes.get(key) and self.processes[key].poll() is None:
                return {'state': 'error', 'message': 'O processo iniciado ainda está ativo, mas não confirmou sua identidade. Consulte o log antes de iniciar outra instância.'}
            if self.specs[key][0]:
                self.select_port(key)
            port, cwd, script, executable, args, _, _ = self.specs[key]
            if key == 'revisor':
                self.paths[key].mkdir(parents=True, exist_ok=True)
            if key == 'artista' and not (cwd/'data/initial.json').is_file():
                return {'state': 'missing', 'message': 'Falta data/initial.json na pasta do Artista.'}
            logs = self.paths['logs']
            logs.mkdir(parents=True, exist_ok=True)
            command = ['-m', 'tatil', 'serve'] if key == 'vistoria' else [str(cwd/script)]
            flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            self.messages.pop(key, None)
            with (logs/f'{key}.log').open('ab') as log:
                process = subprocess.Popen([str(executable), '-B', '-u', *command, *args,
                                            *(['--port', str(port)] if port else [])],
                                           cwd=cwd, stdin=subprocess.DEVNULL, stdout=log,
                                           stderr=subprocess.STDOUT, creationflags=flags)
            self.processes[key] = process
            if not port:
                return self.status(key)
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                time.sleep(.25)
                if process.poll() is not None:
                    break
                status = self.status(key)
                if status['state'] == 'ready':
                    return status
            self.messages[key] = f'A ferramenta não respondeu. Consulte {logs/key}.log.'
            return {'state': 'error', 'message': self.messages[key]}

    def select_port(self, key):
        # Serialize allocation across simultaneous "start all" requests.
        with self.port_lock:
            reserved = {spec[0] for name, spec in self.specs.items() if name != key} | {8790}
            candidates = [self.specs[key][0], self.preferred_ports[key], 0]
            for candidate in candidates:
                if candidate in reserved:
                    continue
                try:
                    with socket.socket() as listener:
                        if os.name == 'nt':
                            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                        listener.bind(('127.0.0.1', candidate))
                        port = listener.getsockname()[1]
                        if port in reserved:
                            continue
                    break
                except OSError:
                    continue
            else:
                raise OSError('Não foi possível selecionar uma porta disponível.')
            self.specs[key] = (port, *self.specs[key][1:])
            self.port_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.port_file.with_suffix('.tmp')
            temporary.write_text(json.dumps({name: spec[0] for name, spec in self.specs.items()
                                             if spec[0]}), encoding='utf-8')
            temporary.replace(self.port_file)

    def start_safe(self, key):
        try:
            for attempt in range(3):
                result = self.start(key)
                process = self.processes.get(key)
                port = self.specs[key][0]
                if result['state'] != 'error' or not port or not process or process.poll() is None or not port_open(port):
                    return result
            return result
        except (OSError, ValueError) as error:
            self.messages[key] = str(error)
            return {'state': 'error', 'message': str(error)}

    def stop(self, key):
        with self.locks[key]:
            process = self.processes.get(key)
            if not process or process.poll() is not None:
                raise ValueError('O Hub só encerra processos iniciados nesta sessão.')
            port = self.specs[key][0]
            if key in {'empacotador','galeria'}:
                health = get_local(port, '/api/gallery/health' if key=='galeria' else '/api/health')
                if health.get('busy') is not False:
                    raise ValueError('Aguarde a ferramenta terminar suas tarefas.')
            if key == 'vistoria':
                status = get_local(port, '/api/status')
                if status.get('app') != 'contador-tatil' or not status.get('token'):
                    raise ValueError('A Vistoria não respondeu ao pedido de encerramento.')
                if (status.get('job') or {}).get('status') == 'running':
                    raise ValueError('Aguarde ou cancele a análise em andamento na Vistoria.')
                connection = HTTPConnection('127.0.0.1', port, timeout=3)
                try:
                    connection.request('POST', '/api/shutdown', body=b'',
                                       headers={'X-Local-Token': status['token']})
                    if connection.getresponse().status != 200:
                        raise ValueError('A Vistoria recusou o pedido de encerramento.')
                finally:
                    connection.close()
            else:
                process.terminate()
            process.wait(timeout=10)
            self.messages.pop(key, None)
            # Windows can briefly accept a TCP probe as the listener closes.
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and port_open(port):
                time.sleep(.1)
            return self.status(key)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    @property
    def host(self):
        return f'127.0.0.1:{self.server.server_port}'

    @property
    def hub(self):
        return self.server.hub

    def send_file_headers(self, status, kind, length, document=False):
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(length))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        if urlsplit(self.path).path.startswith('/gemeo/'):
            self.send_header('Content-Security-Policy',
                             "default-src 'self'; script-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        elif not document:
            self.send_header('Content-Security-Policy',
                             "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        elif kind.startswith(('text/html', 'image/svg+xml')):
            self.send_header('Content-Security-Policy',
                             "default-src 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; sandbox allow-downloads")
        self.end_headers()

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_file_headers(status, 'application/json; charset=utf-8', len(body))
        self.wfile.write(body)

    def send_file(self, path, document=False):
        if not path:
            return self.send_json(404, {'error': 'Arquivo indisponível.'})
        mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        if path.suffix == '.md':
            mime = 'text/plain'
        if mime.startswith('text/'):
            mime += '; charset=utf-8'
        with path.open('rb') as source:
            self.send_file_headers(200, mime, os.fstat(source.fileno()).st_size, document)
            shutil.copyfileobj(source, self.wfile)

    def do_GET(self):
        if self.headers.get('Host') != self.host:
            return self.send_json(403, {'error': 'Host local inválido.'})
        path = unquote(urlsplit(self.path).path)
        if path in STATIC:
            return self.send_file(HUB/'dist'/STATIC[path])
        if path == '/gemeo':
            self.send_response(302)
            self.send_header('Location', '/gemeo/')
            self.end_headers()
            return
        if path.startswith('/gemeo/'):
            name = path.removeprefix('/gemeo/') or 'index.html'
            if name == 'campus.json':
                return self.send_file(within(self.hub.paths['gemeo'], name))
            return self.send_file(within(ROOT/'gemeo-digital-demo/dist', name))
        if path == '/api/health':
            return self.send_json(200, {'app': 'sigabem-hub', 'root': str(HUB)})
        if path == '/api/status':
            with ThreadPoolExecutor() as pool:
                states = dict(zip(self.hub.specs, pool.map(self.hub.status, self.hub.specs)))
            return self.send_json(200, {'services': states, 'report': self.hub.report()})
        if path == '/api/settings':
            docs = {group: [{'title': title, 'url': '/docs/' + quote(name)} for title, name in items
                            if self.hub.document_path(name)] for group, items in DOCUMENTS.items()}
            docs['Operação local'] += [{'title': label, 'url': '/artist-docs/' + name}
                                      for label, name in ARTIST_DOCS.items() if within(self.hub.artist, name)]
            return self.send_json(200, {'token': self.hub.token, 'documents': docs,
                                       'config': str(self.hub.config_path),
                                       'paths': {key: str(value) for key, value in self.hub.paths.items()},
                                       'artist': str(self.hub.artist)})
        if path.startswith('/docs/'):
            name = path.removeprefix('/docs/')
            if name in DOC_FILES:
                return self.send_file(self.hub.document_path(name), document=True)
            if name.startswith('output/sistema/'):
                return self.send_file(self.hub.technical_document(name), document=True)
            prefix = 'output/pdf/vistorias-20261107/'
            if name.startswith(prefix) and Path(name).suffix in REPORT_FILES:
                report_root = self.hub.paths['documentacao']/'pdf/vistorias-20261107'
                return self.send_file(within(report_root, name.removeprefix(prefix)), document=True)
        if path.startswith('/artist-docs/'):
            name = path.removeprefix('/artist-docs/')
            if name in ARTIST_DOCS.values():
                return self.send_file(within(self.hub.artist, name), document=True)
        if path.startswith('/reports/') and Path(path).suffix in REPORT_FILES:
            run, _, name = path.removeprefix('/reports/').partition('/')
            if RUN_ID.fullmatch(run) and name:
                return self.send_file(within(self.hub.paths['homologador']/run, name), document=True)
        self.send_json(404, {'error': 'Página indisponível.'})

    def do_POST(self):
        if (self.headers.get('Host') != self.host or self.headers.get('Origin') != 'http://' + self.host
                or self.headers.get('X-Hub-Token') != self.hub.token):
            return self.send_json(403, {'error': 'Sessão local inválida. Recarregue o Hub.'})
        key = self.path.removeprefix('/api/start/')
        if self.path == '/api/start/all':
            keys = [key for key in self.hub.specs if key != 'homologador']
            with ThreadPoolExecutor() as pool:
                states = dict(zip(keys, pool.map(self.hub.start_safe, keys)))
            return self.send_json(200, states)
        if self.path.startswith('/api/start/') and key in self.hub.specs:
            return self.send_json(200, self.hub.start_safe(key))
        key = self.path.removeprefix('/api/stop/')
        if self.path.startswith('/api/stop/') and key in self.hub.specs and key != 'homologador':
            try:
                return self.send_json(200, self.hub.stop(key))
            except (OSError, HTTPException, ValueError, subprocess.TimeoutExpired) as error:
                return self.send_json(409, {'error': str(error)})
        self.send_json(404, {'error': 'Ferramenta desconhecida.'})


ARTIST_DOCS = {'Manual do Artista': 'LEIA-ME.txt', 'Projeto do Artista': 'PROJETO.txt',
               'Validação do Artista': 'RELATORIO-DE-VALIDACAO.txt'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=HUB/'config.json')
    parser.add_argument('--port', type=int, default=8790)
    args = parser.parse_args()
    hub = Hub(args.config)
    class HubServer(ThreadingHTTPServer):
        allow_reuse_address = False

        def server_bind(self):
            if os.name == 'nt':
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()

    with HubServer(('127.0.0.1', args.port), Handler) as server:
        server.hub = hub
        print(f'Hub Central · {url(server.server_port)}', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()

