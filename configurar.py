"""Prepara ambientes locais e caminhos de uma instalação portátil extraída."""
import argparse
import json
import os
import platform
import subprocess
import sys
import venv
import _winapi
from pathlib import Path

BASE = Path(__file__).resolve().parent


def configure(base=BASE, data_root=None):
    if sys.platform != 'win32' or platform.machine().lower() not in ('amd64', 'x86_64'):
        raise RuntimeError('Este pacote contém runtimes para Windows x64.')
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError('Execute Configurar.cmd com o Python 3.12 incluído no pacote.')
    base = base.resolve()
    config = base/'ferramentas/sigabem/hub/config.json'
    if data_root is None and config.is_file():
        previous=json.loads(config.read_text(encoding='utf-8-sig'))
        if previous.get('data_root'):
            data_root=(config.parent/previous['data_root']).resolve()
    data = (data_root or base/'dados').resolve()
    if not (data/'editor/project.sqlite3').is_file():
        raise RuntimeError('A pasta escolhida não contém editor/project.sqlite3.')
    if not (data/'artista/atelie.sqlite3').is_file():
        raise RuntimeError('A pasta escolhida não contém o banco do Artista.')
    environments = ['vistoria', 'voz', 'homologador']
    if (base/'runtime/packages/transcricao/faster_whisper').is_dir(): environments.append('transcricao')
    for name in environments:
        env = base/'runtime/envs'/name
        venv.EnvBuilder(with_pip=False).create(env)
        site = env/'Lib/site-packages'
        site.mkdir(parents=True, exist_ok=True)
        # The generated path is deliberately local to the destination computer.
        startup=('import site, os; os._sigabem_runtime_dlls = os.add_dll_directory('
                 +ascii(str(base/'runtime/python'))+'); site.addsitedir('
                 +ascii(str(base/'runtime/packages'/name))+')\n')
        (site/'sigabem-portatil.pth').write_text(startup, encoding='ascii')
    specs = json.loads((base/'links.json').read_text(encoding='utf-8'))
    pending = []

    def link_to(destination, target, directory=True):
        destination = destination.absolute()
        target = target.resolve()
        if (not any(destination.is_relative_to(root) for root in (base, data)) or
                not any(destination.parent.resolve().is_relative_to(root) for root in (base, data))):
            raise RuntimeError('Vínculo fora da instalação ou pasta de dados.')
        if not any(target.is_relative_to(root) for root in (base, data)):
            raise RuntimeError('Destino de vínculo fora da instalação ou pasta de dados.')
        if destination.is_junction() or destination.is_symlink():
            if destination.resolve() == target:
                return
            if destination.is_junction():
                destination.rmdir()
            else:
                destination.unlink()
        elif destination.exists():
            if not directory and os.path.samefile(destination,target):
                return
            raise RuntimeError(f'O caminho já contém arquivos: {destination}')
        if not target.exists():
            if not directory:
                raise RuntimeError(f'Destino do vínculo ausente: {target}')
            target.mkdir(parents=True,exist_ok=True)
        destination.parent.mkdir(parents=True, exist_ok=True)
        pending.append(dict(path=str(destination), target=str(target), directory=directory))

    def create_links():
        for item in pending:
            if item['directory']:
                _winapi.CreateJunction(item['target'],item['path'])
            else:
                os.link(item['target'],item['path'])
        pending.clear()

    for item in specs:
        relative = Path(item['path'])
        target = Path(item['target'])
        if relative.is_absolute() or target.is_absolute() or '..' in relative.parts or '..' in target.parts:
            raise RuntimeError('Formato de vínculo inválido.')
        link_to(base/relative, base/target, item['directory'])
    create_links()
    tool = base/'ferramentas/sigabem'
    envs = base/'runtime/envs'
    python = {key: os.path.relpath(envs/env/'Scripts/python.exe', config.parent)
              for key, env in dict(editor='vistoria', empacotador='voz', revisor='vistoria',
                                   vistoria='vistoria', artista='vistoria', homologador='homologador').items()}
    try:
        data_setting=os.path.relpath(data,config.parent)
    except ValueError:
        data_setting=str(data)
    settings = {
        'data_root': data_setting,
        'artista_tools': os.path.relpath(base/'ferramentas/artista', config.parent),
        'python': python,
    }
    # Paths used by the existing command-line utilities resolve to the same
    # configured data. Reconfiguration updates only links created for this layout.
    for path, target in ((tool/'output',data/'documentacao'),
                         (tool/'data',data/'editor'),
                         (tool/'medidas-campo',data/'medidas-campo'),
                         (tool/'campus_app/preparador/workspace',data/'empacotador'),
                         (tool/'revisor/workspace',data/'revisor'),
                         (tool/'campus_app/build',data/'acervo/campus_app/build'),
                         (base/'ferramentas/artista/exports',data/'artista-exports')):
        target.mkdir(parents=True, exist_ok=True)
        link_to(path,target)
    create_links()
    link_to(tool/'data/video-tatil', data/'vistoria')
    link_to(data/'vistoria/models',base/'ferramentas/modelos-vistoria')
    create_links()
    pending_config = config.with_suffix('.tmp')
    pending_config.write_text(json.dumps(settings,ensure_ascii=False,indent=2),encoding='utf-8')
    pending_config.replace(config)
    print('Caminhos configurados. Dados em '+str(data),flush=True)
    return config


def verify(base=BASE):
    checks = {
        'vistoria': 'import cv2,numpy,scipy,imageio_ffmpeg,reportlab,PIL,torch,transformers,pyproj,shapely; from transformers import CLIPModel,CLIPProcessor; print("Vistoria e modelo CLIP disponíveis")',
        'voz': 'import numpy,onnxruntime,soundfile,supertonic,PIL; print("Voz local disponível")',
        'homologador': 'import numpy; print("Runtime do homologador disponível")',
    }
    if (base/'runtime/packages/transcricao/faster_whisper').is_dir():
        checks['transcricao'] = 'import av; from faster_whisper import WhisperModel; print("Transcrição local disponível")'
    for name, code in checks.items():
        subprocess.run([str(base/'runtime/envs'/name/'Scripts/python.exe'),'-B','-c',code],check=True)
    subprocess.run([str(base/'runtime/node/node.exe'),'--version'],check=True)
    for app in ('sigabem','campo'):
        folder=base/'ferramentas/sigabem/homologador/sources'/app
        code="""
const fs = require('node:fs');
const folder = process.argv[1];
const resolve = require('node:module').createRequire(folder + '/package.json');
if (!fs.existsSync(folder + '/node_modules/vitest/vitest.mjs')) {
    throw new Error('Vitest CLI ausente.');
}
resolve.resolve('vite');
console.log('Dependências Node verificadas');
"""
        subprocess.run([str(base/'runtime/node/node.exe'),'-e',code,str(folder)],check=True)
    print('Verificação dos runtimes concluída.',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--dados',type=Path)
    parser.add_argument('--verificar',action='store_true')
    args=parser.parse_args()
    configure(data_root=args.dados)
    if args.verificar:verify()
