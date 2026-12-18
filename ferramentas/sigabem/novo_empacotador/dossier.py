"""Portable review evidence with bounded, non-extracting ZIP verification."""
from __future__ import annotations
import hashlib
import io
import json
import math
import re
import tomllib
import zipfile
import zlib
from .config import ConfigurationError, canonical, configure, digest
from .homologation import decode_preview
from .inspection import build_report
from .assessment import compose
from .comparison import compare

FORMAT = 'sigabem.homologation-dossier/1'
MAX_ARCHIVE = 20*1024*1024
MAX_EXPANDED = 64*1024*1024
MAX_FILES = 4096
README = '''DOSSIÊ DE HOMOLOGAÇÃO SIGABEM
Este ZIP reúne artefatos de inspeção, não é um pacote operacional aprovado.
current/preview.json pode ser inspecionado no SigaBem de homologação.
current/inspection.json e current/sections.json preservam as pendências e os trechos.
configuration contém os textos TOML originais. O include original está indicado
no manifesto; adjustments.toml é a cópia arquivada, sem executar o include.
assessments contém apenas o histórico até a versão escolhida na exportação.
comparison, quando presente, conserva a comparação e os artefatos de origem.
O manifesto lista tamanho e SHA-256 dos arquivos. A conferência não extrai arquivos.
Hashes e validação estrutural não são assinatura de autoria nem certificação física.
Nenhuma avaliação é transferida ou aprovação concedida por este dossiê.
'''
ROLES = {'LEIA-ME.txt': 'readme', 'current/preview.json': 'preview',
    'current/inspection.json': 'inspection', 'current/sections.json': 'sections',
    'configuration/configuration.toml': 'configuration', 'configuration/adjustments.toml': 'adjustments',
    'comparison/comparison.json': 'comparison', 'comparison/source-preview.json': 'source_preview',
    'comparison/source-inspection.json': 'source_inspection', 'comparison/source-sections.json': 'source_sections'}
REQUIRED = {'LEIA-ME.txt', 'current/preview.json', 'current/inspection.json',
            'current/sections.json', 'configuration/configuration.toml'}


def role(name):
    if name in ROLES: return ROLES[name]
    if re.fullmatch(r'assessments/revision-[0-9]{5,10}\.json', name): return 'assessment'
    raise ConfigurationError('Nome de arquivo não permitido no dossiê')


def encoded(value):
    return canonical(value).encode('utf-8')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _json(data):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result: raise ConfigurationError('Campo JSON duplicado no dossiê')
            result[key] = value
        return result
    def invalid(value): raise ConfigurationError('Número JSON não finito no dossiê')
    def number(value):
        result = float(value)
        if not math.isfinite(result): invalid(value)
        return result
    return json.loads(data, object_pairs_hook=pairs, parse_constant=invalid, parse_float=number)


def archive(files, sources, include_reference=None):
    if not REQUIRED <= set(files) or len(files)+1 > MAX_FILES:
        raise ConfigurationError('Arquivos obrigatórios ausentes ou quantidade acima do limite')
    if sum(len(data) for data in files.values()) > MAX_EXPANDED:
        raise ConfigurationError('Dossiê acima do limite de 64 MiB descompactados')
    manifest = {'format': FORMAT, 'schema_version': 1, 'target': 'homologation',
        'operational': False, 'approval_granted': False, 'audio_synthesized': False,
        'publication_performed': False, 'sources': sources,
        'configuration_include_reference': include_reference,
        'files': [{'name': name, 'role': role(name), 'size': len(data), 'sha256': sha(data)} for name, data in sorted(files.items())]}
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name, data in sorted({**files, 'manifest.json': encoded(manifest)}.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED; info.external_attr = 0o100600 << 16
            bundle.writestr(info, data)
    data = output.getvalue()
    if len(data) > MAX_ARCHIVE: raise ConfigurationError('ZIP acima do limite de 20 MiB')
    validate(data)
    return manifest, data


def _inspection(record, transport, sections):
    for artifact in transport['artifacts']: _json(artifact['json'])
    artifacts = decode_preview(transport)
    expected = build_report(artifacts['candidate'], artifacts['action_plan'], artifacts['narrative'], sections,
                            method_version=record['report']['method_version'])
    if record['report'] != expected or record['sha256'] != digest(expected):
        raise ConfigurationError('Relatório não reproduz os artefatos do dossiê')
    if record['key'] != digest({'narrative_key': record['narrative_key'], 'report': expected}) or transport['source']['narrative_key'] != record['narrative_key']:
        raise ConfigurationError('Relatório não pertence à prévia arquivada')
    return artifacts


def _validate(data):
    if not isinstance(data, bytes) or len(data) > MAX_ARCHIVE:
        raise ConfigurationError('Informe ZIP de até 20 MiB')
    with zipfile.ZipFile(io.BytesIO(data)) as bundle:
        entries = bundle.infolist(); names = [entry.filename for entry in entries]
        if len(entries) > MAX_FILES or len(set(names)) != len(names) or 'manifest.json' not in names:
            raise ConfigurationError('ZIP com entradas repetidas, sem manifesto ou acima do limite')
        if sum(entry.file_size for entry in entries) > MAX_EXPANDED:
            raise ConfigurationError('Dossiê acima do limite de 64 MiB descompactados')
        for entry in entries:
            if entry.filename != 'manifest.json': role(entry.filename)
            if entry.is_dir() or entry.flag_bits & 1 or (entry.external_attr >> 16) & 0o170000 not in (0, 0o100000):
                raise ConfigurationError('Diretórios, links e entradas criptografadas não são permitidos')
            if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ConfigurationError('Compressão do ZIP não suportada')
        if bundle.getinfo('manifest.json').file_size > 2*1024*1024:
            raise ConfigurationError('Manifesto acima do limite')
        manifest = _json(bundle.read('manifest.json'))
        if manifest.get('format') != FORMAT or type(manifest.get('schema_version')) is not int or manifest['schema_version'] != 1 or manifest.get('target') != 'homologation':
            raise ConfigurationError('Formato de dossiê desconhecido')
        if any(manifest.get(key) is not False for key in ('operational', 'approval_granted', 'audio_synthesized', 'publication_performed')):
            raise ConfigurationError('O dossiê não pode declarar operação, áudio ou aprovação')
        listed = manifest['files']
        if not isinstance(listed, list) or len({entry['name'] for entry in listed}) != len(listed):
            raise ConfigurationError('Lista de arquivos do manifesto inválida')
        if set(names) != {'manifest.json', *(entry['name'] for entry in listed)} or not REQUIRED <= set(names):
            raise ConfigurationError('ZIP difere da lista do manifesto')
        files = {}
        for entry in listed:
            name = entry['name']; raw = bundle.read(name)
            if entry['role'] != role(name) or type(entry['size']) is not int or entry['size'] != len(raw) or entry['sha256'] != sha(raw):
                raise ConfigurationError('Tamanho, papel ou SHA-256 de arquivo divergente')
            files[name] = raw
    sources = manifest['sources']
    if not isinstance(sources, dict) or set(sources) != {'inspection_key', 'assessment_key', 'comparison_key'}:
        raise ConfigurationError('Seleção de fontes inválida')
    record = _json(files['current/inspection.json'])
    current = _inspection(record, _json(files['current/preview.json']), _json(files['current/sections.json']))
    if sources['inspection_key'] != record['key']: raise ConfigurationError('Fonte do dossiê difere do relatório')
    doc = tomllib.loads(files['configuration/configuration.toml'].decode('utf-8'))
    adjustments = tomllib.loads(files['configuration/adjustments.toml'].decode('utf-8')) if 'configuration/adjustments.toml' in files else None
    config = configure(doc, adjustments)
    if config.effective != current['candidate']['package']['configuration']['effective']:
        raise ConfigurationError('Configuração TOML difere da fonte do candidato')
    if manifest['configuration_include_reference'] != doc.get('adjustments', {}).get('file'):
        raise ConfigurationError('Referência do include diverge do TOML')
    history = sorted(name for name in files if name.startswith('assessments/'))
    previous = None
    for index, name in enumerate(history, 1):
        if name != f'assessments/revision-{index:05d}.json': raise ConfigurationError('Histórico de avaliações incompleto')
        assessed = _json(files[name]); body = assessed['review']
        expected = compose(record['key'], record['report'], previous, body['changes'], body['actor'], body['reason'], body['created_at'])
        if assessed != expected: raise ConfigurationError('Histórico de avaliações não reproduz as decisões')
        previous = assessed
    if sources['assessment_key'] != (previous['key'] if previous else None):
        raise ConfigurationError('Versão selecionada das avaliações difere do histórico')
    comparison_files = {name for name in files if name.startswith('comparison/')}
    if sources['comparison_key'] is None:
        if comparison_files: raise ConfigurationError('Comparação não selecionada contém arquivos')
    else:
        if comparison_files != {name for name in ROLES if name.startswith('comparison/')}:
            raise ConfigurationError('Fontes da comparação incompletas')
        compared = _json(files['comparison/comparison.json']); report = compared['comparison']
        old = _json(files['comparison/source-inspection.json'])
        before = _inspection(old, _json(files['comparison/source-preview.json']), _json(files['comparison/source-sections.json']))
        def context(artifacts): return {key: artifacts['candidate']['package'][key] for key in ('support_profile', 'purpose')}
        expected = compare(old['key'], old['report'], record['key'], record['report'], context(before), context(current))
        if report != expected or compared['key'] != digest(expected) or compared['sha256'] != digest(expected) or sources['comparison_key'] != compared['key']:
            raise ConfigurationError('Comparação não reproduz os relatórios arquivados')
    return {'valid': True, 'dossier_key': digest(manifest), 'files_checked': len(files),
            'manifest': manifest, 'approval_granted': False, 'operational': False,
            'meaning': 'Integridade e consistência dos artefatos verificadas; não é assinatura de autoria nem homologação física.'}


def validate(data):
    try:
        return _validate(data)
    except ConfigurationError:
        raise
    except (zipfile.BadZipFile, zlib.error, ValueError, KeyError, TypeError, AttributeError, EOFError, RuntimeError, NotImplementedError) as error:
        raise ConfigurationError('Dossiê inválido: '+str(error)) from error
