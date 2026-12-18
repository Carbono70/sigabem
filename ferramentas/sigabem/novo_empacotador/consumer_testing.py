"""Controlled local consumer probes, disposable profiles and immutable evidence."""
from __future__ import annotations
import copy
import hashlib
import io
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from .config import ConfigurationError, canonical, digest
from .homologation import decode_preview

BASE = 'http://127.0.0.1:8786'
SERVICE = 'sigabem-homologacao-novo-empacotador'
FORMAT = 'sigabem.consumer-inspection-run/1'
ROOT = Path(__file__).resolve().parents[3]
WORKER = Path(__file__).with_name('consumer_probe.cjs')
MAX_SECONDS = 300
REQUIRED = {'consumer_load', 'preview_import', 'no_operational_controls', 'reject_bad_hash',
    'other_storage_preserved', 'desktop_capture', 'mobile_layout', 'offline_reload', 'offline_help', 'network_guard', 'browser_errors'}
CODES = REQUIRED | {'route_view', 'section_view', 'empty_pair', 'time_budget', 'cancelled', 'runner_error'}
EVIDENCE = re.compile(r'(?:desktop|mobile|failure-check-[0-9]{4,6})\.png')


class TestBusy(ConfigurationError):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None


def local_get(path, maximum):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(BASE+path, timeout=3) as response:
        data = response.read(maximum+1)
    if len(data) > maximum: raise ConfigurationError('Resposta local acima do limite')
    return data


def environment():
    issues = []; runtime = {}
    cache = Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    choices = {'node': [ROOT/'runtime/node/node.exe', cache/'bin/node.exe'],
        'playwright': [ROOT/'runtime/node/node_modules/playwright', cache/'node_modules/playwright'],
        'browser': [Path(os.environ.get('PROGRAMFILES(X86)', 'C:/Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe']}
    for name, paths in choices.items():
        found = next((path for path in paths if (path/'package.json').is_file()), None) if name == 'playwright' else next((path for path in paths if path.is_file()), None)
        if found is None: issues.append(f'Dependência local indisponível: {name}')
        else: runtime[name] = str(found.resolve())
    consumer = {'base': BASE, 'service': SERVICE}
    try:
        app = ROOT/'ferramentas/sigabem/campus_app/homologacao-novo-empacotador'
        build_path = app/'.lovable/pwa-output.json'; build = json.loads(build_path.read_text(encoding='utf-8'))
        public = (app/build['publicDir']).resolve()
        if not public.is_relative_to(app.resolve()) or not build['precacheCount']:
            raise ConfigurationError('Build local de homologação inválido')
        names = sorted(set(build['requiredFiles']) | {'sw.js'})
        if len(names) > 1000: raise ConfigurationError('Inventário do aplicativo acima do limite')
        inventory = {}
        for name in names:
            path = (public/name).resolve()
            if not path.is_relative_to(public) or not path.is_file(): raise ConfigurationError('Arquivo do build indisponível')
            inventory[name] = file_sha(path)
        health = json.loads(local_get('/api/preview-health', 65536))
        if health.get('service') != SERVICE or health.get('local_only') is not True:
            raise ConfigurationError('A porta local não identifica a homologação autorizada')
        if sha(local_get('/_shell.html', 2*1024*1024)) != inventory[build['shell']]:
            raise ConfigurationError('O serviço não está oferecendo o build local inventariado')
        consumer.update(version=health['version'], source_commit=health.get('source_commit'),
                        build_sha256=digest(inventory), files=len(inventory))
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError) as error:
        issues.append('Homologação local indisponível ou divergente: '+str(error)[:400])
    engine = {'worker_sha256': file_sha(WORKER),
        'progress_writer_sha256': file_sha(WORKER.with_name('probe_progress.cjs')),
        'budget_seconds': MAX_SECONDS, 'maximum_failure_screenshots': 20}
    if 'playwright' in runtime:
        package = Path(runtime['playwright'])/'package.json'
        try: engine.update(playwright_version=json.loads(package.read_text())['version'], playwright_package_sha256=file_sha(package))
        except (OSError, ValueError, KeyError) as error: issues.append('Playwright local inválido: '+str(error)[:200])
    if 'node' in runtime: engine['node_sha256'] = file_sha(runtime['node'])
    return {'ready': not issues, 'issues': issues, 'consumer': consumer, 'engine': engine, 'runtime': runtime}


def expected_preview(raw):
    transport = json.loads(raw); parts = decode_preview(transport)
    pairs = parts['candidate']['package']['pairs']; plans = parts['action_plan']['routes']
    return {'routes': {route['id']: pair['id'] for pair in pairs for route in pair['routes']},
            'sections': {(route['route_id'], section['section_id']) for route in plans for section in route['sections']},
            'segments_by_route': {route['id']: route['segment_ids'] for pair in pairs for route in pair['routes']},
            'segments_by_section': {(route['route_id'], section['section_id']): section['segment_ids'] for route in plans for section in route['sections']},
            'empty_pairs': {pair['id'] for pair in pairs if not pair['routes']}}


def _validate_result(result, run_id, dossier_key, preview_sha256, expected):
    if not isinstance(result, dict) or any(result.get(key) != value for key, value in
        (('format', 'sigabem.consumer-probe/1'), ('run_id', run_id), ('dossier_key', dossier_key), ('preview_sha256', preview_sha256))):
        raise ConfigurationError('Resultado do motor não pertence às fontes do teste')
    if result.get('status') not in {'passed', 'failed', 'incomplete', 'cancelled'}:
        raise ConfigurationError('Estado terminal do teste inválido')
    checks = result.get('checks')
    if not isinstance(checks, list) or not checks or len(checks) > 100000:
        raise ConfigurationError('Lista de verificações inválida')
    routes = set(); sections = set(); empty = set(); ids = set()
    for row in checks:
        if row['id'] in ids or not re.fullmatch(r'check-[0-9]{4,6}', row['id']) or row['code'] not in CODES or row['status'] not in {'passed', 'failed', 'incomplete', 'cancelled'}:
            raise ConfigurationError('Verificação inválida ou duplicada')
        ids.add(row['id']); target = row.get('target')
        if target and target.get('route_id'):
            route = target['route_id']
            if route not in expected['routes'] or expected['routes'][route] != target['pair_id']:
                raise ConfigurationError('Verificação aponta para trajeto alheio à prévia')
            if target.get('section_id') and (route, target['section_id']) not in expected['sections']:
                raise ConfigurationError('Verificação aponta para trecho alheio ao trajeto')
            segments = expected['segments_by_section'][(route, target['section_id'])] if target.get('section_id') else expected['segments_by_route'][route]
            if target.get('segment_ids') != segments: raise ConfigurationError('Segmentos da evidência divergem do contexto nativo')
        if row['code'] == 'route_view':
            if target['route_id'] in routes: raise ConfigurationError('Trajeto contado duas vezes')
            routes.add(target['route_id'])
        if row['code'] == 'section_view':
            pair = (target['route_id'], target['section_id'])
            if pair in sections: raise ConfigurationError('Trecho contado duas vezes')
            sections.add(pair)
        if row['code'] == 'empty_pair':
            if target['pair_id'] not in expected['empty_pairs'] or target['pair_id'] in empty: raise ConfigurationError('Par sem trajeto inválido ou duplicado')
            empty.add(target['pair_id'])
        if any(not EVIDENCE.fullmatch(name) for name in row['evidence']):
            raise ConfigurationError('Nome de evidência inválido')
    coverage = result['coverage']
    complete = routes == set(expected['routes']) and sections == set(expected['sections']) and empty == expected['empty_pairs']
    for key, count in {'routes_planned': len(expected['routes']), 'sections_planned': len(expected['sections']),
        'empty_pairs_planned': len(expected['empty_pairs']), 'routes_checked': len(routes),
        'sections_checked': len(sections), 'empty_pairs_checked': len(empty)}.items():
        if type(coverage.get(key)) is not int or coverage[key] != count: raise ConfigurationError('Contagem de cobertura divergente')
    if result['status'] == 'passed':
        if not complete or coverage.get('complete') is not True or any(row['status'] != 'passed' for row in checks) or not REQUIRED <= {row['code'] for row in checks}:
            raise ConfigurationError('Resultado aprovado pelo motor não cobre todas as verificações previstas')
        if result['blocked_requests'] or result['browser_errors'] or not {'desktop.png', 'mobile.png'} <= set(result['evidence_files']):
            raise ConfigurationError('Resultado sem cobertura de rede, erros ou evidências')
    if result['status'] == 'failed' and not any(row['status'] == 'failed' for row in checks):
        raise ConfigurationError('Falha sem evidência de verificação')
    return result


def validate_result(result, run_id, dossier_key, preview_sha256, expected):
    try:
        return _validate_result(result, run_id, dossier_key, preview_sha256, expected)
    except ConfigurationError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ConfigurationError('Estrutura do resultado do teste inválida') from error


class ConsumerTests:
    def __init__(self, workspace, probe=environment, executor=None):
        self.workspace = workspace; self.probe = probe; self.executor = executor or self.execute
        self.lock = threading.RLock(); self.jobs = {}
        self.evidence_root = workspace.root/'consumer_evidence'; self.evidence_root.mkdir(exist_ok=True)

    def folder(self, key):
        if not isinstance(key, str) or not re.fullmatch('[a-f0-9]{32}', key): raise ConfigurationError('ID de teste inválido')
        path = (self.evidence_root/key).resolve()
        if not path.is_relative_to(self.workspace.root): raise ConfigurationError('Evidência fora da biblioteca')
        return path

    def environment(self):
        return {key: value for key, value in self.probe().items() if key != 'runtime'}

    def start(self, dossier_key):
        dossier = self.workspace.dossier(dossier_key)
        data = self.workspace.dossier_archive(dossier_key)
        with zipfile.ZipFile(io.BytesIO(data)) as archive: preview = archive.read('current/preview.json')
        expected = expected_preview(preview); env = self.probe()
        if not env['ready']: raise ConfigurationError('; '.join(env['issues']))
        if env['consumer'].get('base') != BASE or env['consumer'].get('service') != SERVICE:
            raise ConfigurationError('Ambiente fora da homologação local autorizada')
        key = uuid.uuid4().hex
        with self.lock:
            if any(job['status'] in ('queued', 'running') for job in self.jobs.values()): raise TestBusy('Já existe um teste do consumidor em andamento')
            folder = self.folder(key); folder.mkdir()
            (folder/'preview.json').write_bytes(preview)
            job = {'key': key, 'dossier_key': dossier_key, 'status': 'queued', 'phase': 'preparing', 'error': None,
                   'record_key': None, 'cancel': threading.Event(), 'started_at': datetime.now(timezone.utc).isoformat()}
            self.jobs[key] = job
            thread = threading.Thread(target=self.run, args=(job, dossier, preview, expected, env), daemon=True)
            job['thread'] = thread; thread.start()
        return self.job(key)

    def execute(self, job, preview_sha256, env):
        folder = self.folder(job['key']); runtime = env['runtime']
        config = {'run_id': job['key'], 'dossier_key': job['dossier_key'], 'preview_sha256': preview_sha256,
            'preview_path': str(folder/'preview.json'), 'output_dir': str(folder), 'base': BASE,
            'playwright_module': runtime['playwright'], 'browser_path': runtime['browser'], 'budget_ms': MAX_SECONDS*1000}
        config_path = folder/'engine-input.json'; config_path.write_text(canonical(config), encoding='utf-8')
        process = subprocess.Popen([runtime['node'], str(WORKER), str(config_path)], cwd=folder,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        begin = time.monotonic(); cancelled_at = None
        try:
            while True:
                try:
                    process.communicate(timeout=1); break
                except subprocess.TimeoutExpired:
                    if job['cancel'].is_set() and cancelled_at is None: cancelled_at = time.monotonic()
                    if time.monotonic()-begin > MAX_SECONDS+30 or cancelled_at is not None and time.monotonic()-cancelled_at > 20:
                        process.terminate()
                        try: process.communicate(timeout=5)
                        except subprocess.TimeoutExpired: process.kill(); process.communicate()
                        raise ConfigurationError('Motor excedeu o tempo de execução ou de encerramento')
            if not (folder/'result.json').is_file(): raise ConfigurationError('O motor não gerou um resultado verificável')
            return json.loads((folder/'result.json').read_text(encoding='utf-8'))
        finally:
            if process.poll() is None: process.terminate(); process.wait(timeout=5)

    def failure(self, job, preview_sha256, expected, error):
        cancelled = job['cancel'].is_set(); status = 'cancelled' if cancelled else 'failed'
        return {'format': 'sigabem.consumer-probe/1', 'run_id': job['key'], 'dossier_key': job['dossier_key'],
            'preview_sha256': preview_sha256, 'status': status, 'coverage': {'routes_planned': len(expected['routes']),
            'sections_planned': len(expected['sections']), 'empty_pairs_planned': len(expected['empty_pairs']),
            'routes_checked': 0, 'sections_checked': 0, 'empty_pairs_checked': 0, 'complete': False},
            'checks': [{'id': 'check-0001', 'code': 'cancelled' if cancelled else 'runner_error', 'title': 'Executar motor de homologação',
                'status': status, 'target': None, 'message': str(error)[:2000], 'duration_ms': 0, 'evidence': []}],
            'blocked_requests': [], 'browser_errors': [], 'browser_version': None, 'evidence_files': []}

    def artifacts(self, key, names):
        if not isinstance(names, list) or len(set(names)) != len(names): raise ConfigurationError('Lista de evidências inválida')
        files = []
        for name in names:
            if not isinstance(name, str) or not EVIDENCE.fullmatch(name): raise ConfigurationError('Nome de evidência inválido')
            path = (self.folder(key)/name).resolve()
            if not path.is_relative_to(self.folder(key)): raise ConfigurationError('Evidência fora do teste')
            data = path.read_bytes()
            if len(data) > 10*1024*1024 or not data.startswith(b'\x89PNG\r\n\x1a\n'): raise ConfigurationError('Evidência PNG inválida')
            files.append({'name': name, 'size': len(data), 'sha256': sha(data), 'mime': 'image/png'})
        return files

    def run(self, job, dossier, preview, expected, env):
        preview_sha256 = sha(preview)
        observed_after = None
        try:
            job['status'] = 'running'; job['phase'] = 'browser'
            try:
                result = self.executor(job, preview_sha256, env)
                validate_result(result, job['key'], job['dossier_key'], preview_sha256, expected)
                after = self.probe()
                observed_after = {key: value for key, value in after.items() if key != 'runtime'}
                if not after['ready'] or after['consumer'].get('build_sha256') != env['consumer'].get('build_sha256') or after['engine'] != env['engine']:
                    raise ConfigurationError('Aplicativo ou motor mudou durante o teste; resultado não consolidado')
                artifacts = self.artifacts(job['key'], result['evidence_files'])
                if any(name not in result['evidence_files'] for row in result['checks'] for name in row['evidence']): raise ConfigurationError('Evidência de verificação não arquivada')
            except Exception as error:
                result = self.failure(job, preview_sha256, expected, error); artifacts = []
            with self.lock:
                job['phase'] = 'archiving'
                if job['cancel'].is_set() and result['status'] != 'cancelled':
                    result = copy.deepcopy(result); result['status'] = 'cancelled'
                    result['checks'].append({'id': 'check-'+str(len(result['checks'])+1).zfill(4), 'code': 'cancelled',
                        'title': 'Cancelar antes da consolidação', 'status': 'cancelled', 'target': None,
                        'message': 'Cancelamento solicitado antes da gravação final.', 'duration_ms': 0, 'evidence': []})
            body = {'format': FORMAT, 'id': job['key'], 'dossier_key': job['dossier_key'],
                'dossier_manifest_sha256': dossier['sha256'], 'preview_sha256': preview_sha256,
                'started_at': job['started_at'], 'finished_at': datetime.now(timezone.utc).isoformat(),
                'consumer': env['consumer'], 'engine': env['engine'], 'environment_after': observed_after, 'result': result, 'artifacts': artifacts,
                'approval_granted': False, 'audio_tested': False, 'publication_performed': False,
                'limitations': ['Testa a inspeção de prévias no consumidor local, não a navegação operacional.',
                    'Não avalia escuta, qualidade de áudio ou condições físicas.', 'Perfil de navegador descartável; não acessa mapas ou sessões do perfil do usuário.']}
            self.workspace._write('consumer_runs', job['key'], {'key': job['key'], 'sha256': digest(body), 'run': body})
            with self.lock: job['record_key'] = job['key']; job['status'] = result['status']; job['phase'] = 'finished'
        except Exception as error:
            with self.lock: job['status'] = 'failed'; job['phase'] = 'archive_failed'; job['error'] = str(error)[:2000]

    def job(self, key):
        self.folder(key)
        with self.lock:
            job = self.jobs.get(key)
            if job is None:
                record = self.record(key); return {'key': key, 'dossier_key': record['run']['dossier_key'], 'status': record['run']['result']['status'], 'record_key': key, 'phase': 'finished', 'error': None}
            result = {name: value for name, value in job.items() if name not in ('cancel', 'thread')}
        try:
            progress = json.loads((self.folder(key)/'progress.json').read_text(encoding='utf-8'))
            if progress.get('run_id') == key: result['progress'] = {'current': str(progress.get('current', ''))[:500], 'checks': progress.get('checks_count', len(progress.get('checks', []))), 'coverage': progress.get('coverage')}
        except (OSError, ValueError, TypeError, AttributeError): pass
        return result

    def cancel(self, key):
        with self.lock:
            if key not in self.jobs or self.jobs[key]['status'] not in ('queued', 'running') or self.jobs[key]['phase'] == 'archiving': raise TestBusy('A execução já está consolidada ou não está nesta sessão')
            self.jobs[key]['cancel'].set()
            try: (self.folder(key)/'cancel').write_text('cancel', encoding='ascii')
            except OSError: pass
        return self.job(key)

    def record(self, key):
        try:
            return self._record(key)
        except ConfigurationError:
            raise
        except (ValueError, KeyError, TypeError, AttributeError, StopIteration) as error:
            raise ConfigurationError('Estrutura do registro do teste inválida') from error

    def _record(self, key):
        self.folder(key); record = self.workspace.read('consumer_runs', key)
        if not isinstance(record, dict) or not isinstance(record.get('run'), dict): raise ConfigurationError('Registro do teste inválido')
        body = record['run']
        if record['key'] != key or body['id'] != key or body['format'] != FORMAT or record['sha256'] != digest(body) or any(body.get(field) is not False for field in ('approval_granted', 'audio_tested', 'publication_performed')):
            raise ConfigurationError('Registro do teste difere do hash ou da finalidade')
        if body['consumer']['base'] != BASE or body['consumer']['service'] != SERVICE:
            raise ConfigurationError('Registro de consumidor fora da homologação local')
        dossier = self.workspace.read('dossiers', body['dossier_key'])
        raw = (self.folder(key)/'preview.json').read_bytes()
        source = next(item for item in dossier['manifest']['files'] if item['name'] == 'current/preview.json')
        if dossier['key'] != body['dossier_key'] or dossier['sha256'] != body['dossier_manifest_sha256'] or digest(dossier['manifest']) != dossier['sha256'] or sha(raw) != body['preview_sha256'] or source['sha256'] != sha(raw):
            raise ConfigurationError('Fonte do teste difere do dossiê arquivado')
        validate_result(body['result'], key, body['dossier_key'], body['preview_sha256'], expected_preview(raw))
        if self.artifacts(key, [entry['name'] for entry in body['artifacts']]) != body['artifacts']:
            raise ConfigurationError('Evidência do teste difere do hash arquivado')
        return record

    def evidence(self, key, name):
        record = self.record(key)
        if name not in {entry['name'] for entry in record['run']['artifacts']}: raise ConfigurationError('Evidência não pertence ao teste')
        return (self.folder(key)/name).read_bytes()

    def history(self, dossier_key):
        self.workspace.read('dossiers', dossier_key); rows = []; issues = []
        for path in (self.workspace.root/'consumer_runs').glob('*.json'):
            try:
                record = self.workspace.read('consumer_runs', path.stem); body = record['run']
                if record['key'] != path.stem or record['sha256'] != digest(body): raise ConfigurationError('Registro divergente')
                if body['dossier_key'] == dossier_key: rows.append({'key': path.stem, 'status': body['result']['status'], 'started_at': body['started_at'], 'finished_at': body['finished_at'], 'consumer_version': body['consumer'].get('version')})
            except (ConfigurationError, ValueError, KeyError, TypeError, OSError): issues.append({'file': path.name, 'issue': 'consumer_test_requires_review'})
        return {'dossier_key': dossier_key, 'runs': sorted(rows, key=lambda row: (row['started_at'], row['key'])), 'issues': issues}

    def close(self):
        with self.lock: jobs = [job for job in self.jobs.values() if job['status'] in ('queued', 'running')]
        for job in jobs:
            try: self.cancel(job['key'])
            except ConfigurationError: pass
        for job in jobs: job['thread'].join(timeout=5)
