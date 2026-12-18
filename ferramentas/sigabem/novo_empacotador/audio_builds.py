"""Local background candidate builds, with a separate voice Python process."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
import uuid
from .config import ConfigurationError, digest

ROOT = Path(__file__).resolve().parents[3]
TERMINAL = {'completed', 'failed', 'needs_review'}


def transient_io(operation):
    # Windows can briefly deny opening/replacing a file while another handle
    # closes during an atomic status update. Retry without changing permissions.
    deadline = time.monotonic() + 1
    while True:
        try:
            return operation()
        except PermissionError:
            if os.name != 'nt' or time.monotonic() >= deadline: raise
            time.sleep(.01)


def save(path, value):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8'))
            stream.flush(); os.fsync(stream.fileno())
        transient_io(lambda: os.replace(temporary, path))
    finally:
        if temporary is not None: temporary.unlink(missing_ok=True)


class AudioBuilds:
    def __init__(self, workspace, *, executor=None):
        self.workspace = workspace; self.root = workspace.root / 'audio_builds'
        self.executor = executor; self.lock = threading.RLock(); self.threads = {}

    def folder(self, identifier):
        if not isinstance(identifier, str) or not re.fullmatch('[a-f0-9]{32}', identifier):
            raise ConfigurationError('Identificador de geração inválido')
        from .recording_library import _containment_path
        folder = (self.root / identifier).resolve()
        root = self.root.resolve()
        if (not _containment_path(root).is_relative_to(_containment_path(self.workspace.root))
                or not _containment_path(folder).is_relative_to(_containment_path(root))):
            raise ConfigurationError('Pasta da geração fora da biblioteca')
        return folder

    def get(self, identifier):
        path = self.folder(identifier) / 'status.json'
        def read():
            with path.open('rb') as stream: return stream.read(1024*1024 + 1)
        raw = transient_io(read)
        if len(raw) > 1024*1024: raise ConfigurationError('Estado da geração acima do limite')
        result = json.loads(raw)
        if result.get('id') != identifier: raise ConfigurationError('Estado de outra geração')
        return result

    def unlock(self, identifier):
        path = self.root / 'active.lock'
        try:
            if transient_io(lambda: path.read_text(encoding='utf-8')) == identifier:
                transient_io(path.unlink)
        except FileNotFoundError:
            pass

    def start(self, preparation_key):
        if not isinstance(preparation_key, str) or not re.fullmatch('[a-f0-9]{64}', preparation_key):
            raise ConfigurationError('Chave de preparação inválida')
        if not self.workspace._path('package_preparations', preparation_key).is_file():
            raise ConfigurationError('Preparação registrada não encontrada')
        with self.lock:
            self.folder('0'*32)  # Validate the root before any write.
            self.root.mkdir(exist_ok=True)
            active = self.root / 'active.lock'
            if active.exists():
                raise ConfigurationError('Já existe uma geração em andamento ou uma interrupção a conferir. Não será iniciada outra geração.')
            identifier = uuid.uuid4().hex
            with active.open('x', encoding='utf-8') as stream: stream.write(identifier)
            try:
                folder = self.folder(identifier); folder.mkdir()
                request = {'id':identifier, 'preparation_key':preparation_key}
                save(folder / 'request.json', request)
                status = {**request, 'status':'queued', 'phase':'queued', 'approval_granted':False}
                save(folder / 'status.json', status)
                self.threads = {key:thread for key,thread in self.threads.items() if thread.is_alive()}
                thread = threading.Thread(target=self.execute, args=(identifier,), daemon=True)
                self.threads[identifier] = thread; thread.start()
                return status
            except Exception:
                self.unlock(identifier); raise

    def wait(self, identifier, timeout=10):
        thread = self.threads.get(identifier)
        if thread:
            thread.join(timeout)
            if thread.is_alive(): raise ConfigurationError('A tarefa ainda está finalizando')

    def execute(self, identifier):
        folder = self.folder(identifier)
        try:
            if self.executor:
                self.executor(identifier)
            else:
                python = ROOT / 'runtime/envs/voz/Scripts/python.exe'
                if not python.is_file(): raise ConfigurationError('Ambiente Python de voz não encontrado')
                env = {**os.environ, 'PYTHONPATH':str(ROOT / 'ferramentas/sigabem'), 'PYTHONIOENCODING':'utf-8'}
                with (folder / 'worker.log').open('wb') as log:
                    process = subprocess.Popen([str(python), '-B', '-m', 'novo_empacotador.audio_builds', '--workspace', str(self.workspace.root), '--id', identifier],
                        cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                    process.wait()
            if self.get(identifier)['status'] not in TERMINAL:
                raise ConfigurationError('O processo de geração terminou sem resultado; consulte worker.log.')
        except Exception as error:
            current = self.get(identifier)
            save(folder / 'status.json', {**current, 'status':'failed', 'error':str(error)[:4000]})
        finally:
            self.unlock(identifier)

    def report(self, identifier):
        status = self.get(identifier); folder = self.folder(identifier)
        filename = 'preflight.json' if status['status'] == 'needs_review' else 'receipt.json' if status['status'] == 'completed' else None
        if filename:
            result = json.loads((folder / filename).read_text(encoding='utf-8'))
            if result.get('key') != digest({k:v for k,v in result.items() if k != 'key'}):
                raise ConfigurationError('Relatório da geração mudou')
            return result
        return status

    def archive(self, identifier):
        status = self.get(identifier)
        if status['status'] != 'completed': raise ConfigurationError('O ZIP ainda não está disponível')
        folder = self.folder(identifier)
        receipt = json.loads((folder / 'receipt.json').read_text(encoding='utf-8'))
        if receipt.get('key') != digest({k:v for k,v in receipt.items() if k != 'key'}) or status['result']['receipt_key'] != receipt['key']:
            raise ConfigurationError('Recibo da geração mudou')
        with (folder / 'candidate.zip').open('rb') as stream: data = stream.read(50*1024*1024 + 1)
        if len(data) != receipt['archive_bytes'] or hashlib.sha256(data).hexdigest() != receipt['archive_sha256']:
            raise ConfigurationError('O ZIP difere dos bytes verificados')
        return data


def build(workspace, identifier, *, jobs=None, encoder=None, model=None, inventory=None):
    from . import speech_binding, voice_metadata, recorded_archive
    from .speech_renderer import validate_settings
    from .speech_jobs import SpeechJobs
    from .mp3_encoding import Mp3Cache
    manager = AudioBuilds(workspace); folder = manager.folder(identifier)
    request = json.loads((folder / 'request.json').read_text(encoding='utf-8'))
    if request.get('id') != identifier: raise ConfigurationError('Pedido de outra geração')
    def phase(value, **extra):
        save(folder / 'status.json', {**request, 'status':'running', 'phase':value, 'approval_granted':False, **extra})
    try:
        phase('sources')
        preparation = workspace.package_preparation(request['preparation_key'])
        candidate = workspace.candidate(preparation['preparation']['candidate_key'])
        plan = speech_binding.plan(preparation, candidate, method_version='speech-binding/2')
        if not plan['complete']:
            save(folder / 'preflight.json', plan)
            save(folder / 'status.json', {**request, 'status':'needs_review', 'phase':'texts', 'gap_count':len(plan['gaps']),
                'gaps':plan['gaps'][:50], 'error':'Complete os textos indicados antes de gerar os áudios.', 'approval_granted':False})
            return
        audio = candidate['package']['configuration']['effective']['configuration']['audio']
        validate_settings(audio)
        model = model or ROOT / 'ferramentas/sigabem/campus_app/models/audition/supertonic-2'
        inventory = inventory or json.loads(Path(__file__).with_name('audio_model_inventory.json').read_text(encoding='utf-8'))
        jobs = jobs or SpeechJobs(workspace.root / 'recording_library', folder / 'speech_jobs', model, inventory)
        encoder = encoder or Mp3Cache(workspace.root / 'mp3_cache', ROOT / 'runtime/packages/vistoria/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe')
        phase('recordings', targets=len(plan['targets']))
        bound = speech_binding.produce(preparation, candidate, jobs, encoder, method_version='speech-binding/2')
        phase('voice_metadata')
        voiced = voice_metadata.complete(bound, candidate, jobs.library, model, inventory)
        if workspace.package_preparation(preparation['key']) != preparation: raise ConfigurationError('As fontes da preparação mudaram durante a geração')
        asset_key = preparation['preparation'].get('asset_set_key')
        assets = workspace.map_assets(asset_key) if asset_key else None
        photo = workspace.map_photo_bytes(asset_key) if assets and assets['assets'].get('map_media') else None
        phase('archive')
        receipt = recorded_archive.assemble(preparation, voiced, folder / 'candidate.zip', asset_record=assets, photo_data=photo,
            interface_test=preparation['preparation']['identity']['purpose']=='interface_test')
        save(folder / 'receipt.json', receipt)
        save(folder / 'status.json', {**request, 'status':'completed', 'phase':'completed', 'approval_granted':False,
            'result':{k:receipt[k] for k in ('key','archive_bytes','archive_sha256','audio_verified_count')} | {'receipt_key':receipt['key']}})
    except Exception as error:
        current = manager.get(identifier)
        save(folder / 'status.json', {**current, 'status':'failed', 'error':str(error)[:4000]})
    finally:
        manager.unlock(identifier)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--workspace', type=Path, required=True); parser.add_argument('--id', required=True)
    arguments = parser.parse_args()
    from .workspace import Workspace
    build(Workspace(arguments.workspace), arguments.id)
