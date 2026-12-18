"""Text-only interface rehearsal from a frozen preparation; no voice pipeline."""
import copy
import hashlib
from html import escape
import io
import os
import re
from pathlib import Path
import tempfile
import zipfile

from .config import ConfigurationError, canonical, digest
from .distribution import project
from .package_files import MANIFEST, PHOTO, MAX_ARCHIVE, verify_assets
from .archive_import import validate_archive
from .non_audio_finalization import PLACEHOLDER

FORMAT = 'sigabem.screen-reader-archive/1'
FEATURE = 'screen-reader-text-v1'
MIN_VERSION = '0.23.0'
# A complete textual campus map exceeds the older 32 MiB assembly budget.
# Keep the ZIP within the consumer's legacy 50/200 MiB compressed/expanded
# limits; this does not change the separate recorded-package assembly path.
MAX_TEXT_MANIFEST = 128 * 1024 * 1024
MAX_EXPANDED = 200 * 1024 * 1024
UNAVAILABLE = 'Instrução indisponível neste pacote de teste. Não prossiga com base nesta etapa. Consulte as pendências de revisão.'
AUDIO_FEATURES = {'recorded-audio-v1', 'voice-info-v1', 'mp3-audio-v1', 'recorded-audio-playlists-v1'}
AUDIO_FIELDS = {'audio_id', 'audio_ids', 'audio_playlist_id', 'audio_playlist_ids', 'overview_audio_id', 'overview_audio_ids', 'farewell_audio_id', 'farewell_audio_ids'}


def _require(ok, message):
    if not ok:
        raise ConfigurationError(message)


def _strip_audio(value):
    if isinstance(value, list):
        return [_strip_audio(row) for row in value]
    if isinstance(value, dict):
        return {key: _strip_audio(row) for key, row in value.items() if key not in AUDIO_FIELDS}
    return value


def project_text(preparation, adaptation_record=None, *, minimum_app_version=None):
    body = preparation['preparation']
    _require(preparation.get('sha256') == digest(body), 'Preparação alterada antes da exportação sem áudio')
    source = body['manifest_draft']
    _require(all(source.get(k) == body['identity'].get(k) for k in ('package_id', 'package_version')), 'Identidade da preparação divergente')
    _require(source.get('routes') and all(r.get('status') == 'draft' and r.get('eligible') is False for r in source['routes']), 'Esta exportação exige trajetos em rascunho, sem liberação para caminhada')
    manifest, removed = project(source)
    manifest = _strip_audio(manifest)
    for key in ('voice_info', 'audio_playlists'):
        manifest.pop(key, None)
    manifest.update(schema_version=2, audio=[], audio_mode='screen_reader', publication_status='interface_test')
    # Separate identity avoids collisions with installed recorded variants.
    original_id = source['package_id']
    base_id = original_id if len(original_id) <= 116 else original_id[:100] + '-' + digest(original_id)[:14]
    manifest['package_id'] = base_id + '-leitor-tela'
    compatibility = manifest.setdefault('compatibility', {'app_id': 'sigabem'})
    def version(value):
        try:
            parts = tuple(int(p) for p in value.split('.'))
            _require(len(parts) == 3, 'Versão de compatibilidade inválida')
            return parts
        except (AttributeError, ValueError) as error:
            raise ConfigurationError('Versão de compatibilidade inválida') from error
    versions=[compatibility.get('min_app_version', MIN_VERSION), MIN_VERSION]
    if minimum_app_version is not None:
        _require(isinstance(minimum_app_version,str) and re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)',minimum_app_version), 'Versão mínima do consumidor inválida')
        _require(version(minimum_app_version)>=version(MIN_VERSION), 'A versão mínima explícita não pode reduzir o contrato textual')
        versions.append(minimum_app_version)
    compatibility['min_app_version'] = max(versions, key=version)
    if compatibility.get('max_app_version') is not None:
        _require(version(compatibility['max_app_version']) >= version(compatibility['min_app_version']), 'O intervalo original de compatibilidade não permite o consumidor sem áudio')
    compatibility['required_features'] = sorted(set(compatibility.get('required_features', [])) - AUDIO_FEATURES | {FEATURE})
    gaps = []
    def content(row, collection, field='text'):
        text = row.get(field)
        if not isinstance(text, str) or not text.strip() or PLACEHOLDER.search(text):
            gaps.append({'collection': collection, 'id': row['id'], 'field': field, 'original_text': text})
            row[field] = UNAVAILABLE
            if field == 'text' and 'text_hash' in row:
                row['text_hash'] = hashlib.sha256(UNAVAILABLE.encode()).hexdigest()
    for row in manifest['instructions']:
        content(row, 'instructions')
    instructions = {row['id']: row for row in manifest['instructions']}
    for row in manifest.get('sections', []):
        if not isinstance(row.get('text'), str) or not row['text'].strip():
            row['text'] = '\n\n'.join(instructions[key]['text'] for key in row['instruction_ids'])
        else:
            content(row, 'sections')
    metadata_defaults = []
    for row in manifest.get('navigation_texts', {}).get('entries', []):
        content(row, 'navigation_texts')
        defaults = {'orientation_basis': 'Orientação não verificada; somente ensaio da interface.',
                    'conditions': [], 'evidence_refs': [], 'source_refs': [], 'review_notes': []}
        for field, value in defaults.items():
            if field not in row:
                row[field] = copy.deepcopy(value)
                metadata_defaults.append({'text_id': row['id'], 'field': field, 'value': value})
    for route in manifest['routes']:
        route.update(interface_test=True)
        for field in ('overview', 'farewell_text'):
            if route.get(field) is not None:
                content(route, 'routes', field)
    if adaptation_record is not None:
        adaptation = adaptation_record['adaptation']
        _require(adaptation_record['key'] == body['adaptation_key'] and adaptation_record['sha256'] == body['adaptation_sha256'] == digest(adaptation), 'As fases propostas não pertencem à preparação congelada')
    return manifest, gaps, removed, metadata_defaults


def build(preparation, *, asset_record=None, photo_data=None, adaptation_record=None, minimum_app_version=None):
    """Return deterministic bytes only after exact real-importer acceptance."""
    pending = verify_assets(preparation, asset_record, photo_data)
    _require(not pending, 'A capa congelada ainda possui pendências')
    manifest, gaps, removed, metadata_defaults = project_text(preparation, adaptation_record,minimum_app_version=minimum_app_version)
    encoded = canonical(manifest).encode('utf-8')
    _require(len(encoded) <= MAX_TEXT_MANIFEST, 'Manifesto textual acima de 128 MiB')
    paragraphs = [
        'SIGABEM: PACOTE SEM ÁUDIO PARA LEITOR DE TELA',
        'Este é um pacote para teste da interface na homologação. Não está aprovado para orientar uma caminhada.',
        'Importe o ZIP em Mapas no SigaBem de homologação, versão ' + manifest['compatibility']['min_app_version'] + ' ou posterior, respeitando o intervalo de compatibilidade declarado. O aplicativo usará o leitor de tela do aparelho. Este pacote não contém gravações.',
        'Escolha Orientação auxiliar ao piso tátil, selecione o mapa e os pontos de origem e destino. Use a opção de ensaio da interface disponível no trajeto.',
        'Leia a instrução atual com seu leitor de tela. Os botões de consulta permitem revisar o texto; a confirmação de uma etapa é uma ação separada. No ensaio, as confirmações são simuladas e não indicam deslocamento físico.',
        'Se encontrar uma instrução indisponível, registre a etapa para revisão. Não a use para se deslocar. A ausência de áudio não elimina as pendências de conteúdo ou de campo.',
        ('Na homologação 0.24.0 ou posterior, textos de preparação, chegada e despedida ainda em revisão podem aparecer identificados no ensaio da interface. Isso não os aprova para deslocamento. Consulte também TEXTOS-EM-REVISAO.txt.'
         if tuple(map(int,manifest['compatibility']['min_app_version'].split('.'))) >= (0,24,0)
         else 'Textos de preparação, chegada e despedida ainda sem associação aprovada não aparecem como orientação ativa no aplicativo. Consulte TEXTOS-EM-REVISAO.txt, incluído neste ZIP, para revisá-los com leitor de tela. Eles não estão aprovados para deslocamento.'),
        'Para ler todo o conteúdo por títulos, listas e links, extraia o ZIP e abra INSTRUCOES.html no navegador. O documento funciona offline e não reproduz áudio.',
        f'Instruções ou textos indisponíveis: {len(gaps)}. Bloqueios preservados da preparação: {len(preparation["preparation"].get("blockers", []))}.',
        'Identificação do mapa: ' + manifest['package_id'] + '. Versão: ' + manifest['package_version'] + '.',
    ]
    files = {MANIFEST: encoded, 'LEIA-ME.txt': ('\n\n'.join(paragraphs) + '\n').encode('utf-8')}
    phase_names = {'departure_preparation': 'Preparação: antes do início do trajeto',
                   'arrival_guidance': 'Chegada: após a confirmação final', 'farewell': 'Despedida',
                   'alternative_summary': 'Resumo da alternativa', 'journey_overview': 'Visão geral do trajeto',
                   'destination_entry': 'Entrada no destino'}
    phase_lines = ['TEXTOS DAS FASES PARA REVISÃO',
                   'Somente revisão de conteúdo. Este documento não ativa fases no aplicativo nem aprova orientações para caminhada. Os estados de revisão e verificação continuam os da preparação.']
    review_labels = {'draft': 'rascunho', 'in_review': 'em revisão', 'approved': 'aprovado',
                     'unverified': 'não verificado', 'confirmed': 'confirmado',
                     'not_applicable': 'não se aplica', 'conflicting': 'conflitante'}
    html = ['<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; base-uri &apos;none&apos;; form-action &apos;none&apos;">',
            '<title>Instruções para revisão — SigaBem sem áudio</title></head><body>',
            '<a href="#conteudo">Ir para os trajetos</a><header><h1>SigaBem: instruções para revisão</h1>',
            '<p>Pacote de teste. Não aprovado para caminhada. Este documento é uma consulta de textos, não acompanha deslocamentos nem confirma etapas.</p>',
            '<p>Use os títulos e as listas do seu leitor de tela. Há textos indisponíveis e fases em revisão; a apresentação aqui não os ativa no aplicativo.</p></header>',
            '<nav aria-label="Trajetos"><h2>Escolha um trajeto pela origem</h2>']
    names = {row['id']: row.get('name', row['id']) for row in manifest['pois']}
    rankings = {row['route_id']: row for row in manifest.get('producer_route_ranking', {}).get('entries', [])}
    labels = {}
    origins = {}
    for index, route in enumerate(manifest['routes'], 1):
        rank = rankings.get(route['id'])
        variant = ('Recomendada pelo cálculo, em revisão' if rank['recommended'] else 'Alternativa ' + str(rank['rank'])) if rank else 'Opção ' + str(index)
        labels[route['id']] = route['title'].replace(' → ', ' para ') + ' — ' + variant
        origins.setdefault(route['origin'], []).append((index, route))
    for origin, rows in origins.items():
        html.append('<h3>Partindo de ' + escape(names.get(origin, origin)) + '</h3><ol>')
        for index, route in rows:
            html.append(f'<li><a href="#trajeto-{index}">{escape(labels[route["id"]])}</a></li>')
        html.append('</ol>')
    html.append('</nav><main id="conteudo">')
    instructions = {row['id']: row for row in manifest['instructions']}
    sections = {row['id']: row for row in manifest.get('sections', [])}
    def paragraphs(text):
        return ''.join('<p>' + escape(part) + '</p>' for part in text.split('\n') if part.strip())
    for index, route in enumerate(manifest['routes'], 1):
        phase_lines.append('Trajeto: ' + labels[route['id']] + '. Identificador: ' + route['id'])
        html.append(f'<section aria-labelledby="trajeto-{index}"><h2 id="trajeto-{index}">{escape(labels[route["id"]])}</h2>')
        phase_html = []
        for row in manifest.get('navigation_texts', {}).get('entries', []):
            if row.get('target_type') == 'route' and row.get('target_id') == route['id']:
                review = review_labels.get(row['review_status'], row['review_status'])
                facts = review_labels.get(row['fact_check_status'], row['fact_check_status'])
                phase_lines.extend([phase_names.get(row['purpose'], row['purpose']),
                                    'Revisão: ' + review + '. Verificação dos fatos: ' + facts + '.',
                                    row['text']])
                phase_html.append((row['purpose'], '<h3>' + escape(phase_names.get(row['purpose'], row['purpose'])) + '</h3>'
                                  + '<p>Revisão: ' + escape(review) + '. Verificação dos fatos: ' + escape(facts) + '.</p>' + paragraphs(row['text'])))
        after_phases = {'arrival_guidance', 'destination_entry', 'farewell'}
        html.extend(content for purpose, content in phase_html if purpose not in after_phases)
        html.append('<h3>Instruções do percurso para consulta</h3>')
        for number, section_id in enumerate(route['section_ids'], 1):
            section = sections[section_id]
            html.append('<h4>Trecho ' + str(number) + ': ' + escape(section['title']) + '</h4><ol>')
            for instruction_id in section['instruction_ids']:
                instruction = instructions[instruction_id]
                html.append('<li>' + paragraphs(instruction['text']) + '</li>')
            html.append('</ol>')
        html.extend(content for purpose, content in phase_html if purpose in after_phases)
        html.append('<p><a href="#conteudo">Voltar ao início dos trajetos</a></p></section>')
    files['TEXTOS-EM-REVISAO.txt'] = ('\n\n'.join(phase_lines) + '\n').encode('utf-8')
    html.append('</main></body></html>')
    files['INSTRUCOES.html'] = '\n'.join(html).encode('utf-8')
    if photo_data is not None:
        files[PHOTO] = photo_data
    _require(sum(map(len, files.values())) <= MAX_EXPANDED, 'Conteúdo textual expandido acima de 200 MiB')
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data, compresslevel=9)
    data = output.getvalue()
    _require(len(data) <= MAX_ARCHIVE, 'ZIP acima de 50 MiB')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        _require(archive.namelist() == sorted(files) and archive.testzip() is None and all(archive.read(k) == v for k, v in files.items()), 'ZIP não preservou os arquivos esperados')
    imported = validate_archive(data)
    _require(imported['accepted'] and imported.get('manifest') == manifest and imported.get('audio_verified_count') == 0 and imported.get('media_error') is None, 'O importador da homologação rejeitou o pacote sem áudio: ' + '; '.join(imported.get('errors', [])))
    receipt = {'format': FORMAT, 'preparation_key': preparation['key'], 'preparation_sha256': preparation['sha256'],
               'source_manifest_sha256': digest(preparation['preparation']['manifest_draft']),
               'manifest_sha256': digest(manifest), 'archive_sha256': hashlib.sha256(data).hexdigest(), 'archive_bytes': len(data),
               'identity': {k: manifest[k] for k in ('package_id', 'package_version')}, 'content_gaps': gaps,
               'rehearsal_metadata_defaults': metadata_defaults,
               'active_phase_bindings': copy.deepcopy(manifest.get('navigation_texts', {}).get('bindings', [])),
               'proposed_phase_bindings_not_activated': copy.deepcopy(adaptation_record['adaptation'].get('proposed_navigation_bindings', [])) if adaptation_record else [],
               'preparation_blockers': copy.deepcopy(preparation['preparation'].get('blockers', [])), 'removed_audit': removed,
               'entries': [{'path': k, 'bytes': len(v), 'sha256': hashlib.sha256(v).hexdigest()} for k, v in sorted(files.items())],
               'consumer_import_accepted': True, 'consumer_evidence_sha256': digest(imported), 'audio_verified_count': 0,
               'recording_files_included': False, 'operational_export_available': False, 'approval_granted': False, 'publication_performed': False}
    if minimum_app_version is not None:
        receipt['export_options']={'minimum_app_version':minimum_app_version}
    return {'key': digest(receipt), **receipt}, data


def build_from_workspace(workspace, key):
    preparation = workspace.package_preparation(key)
    asset_key = preparation['preparation'].get('asset_set_key')
    assets = workspace.map_assets(asset_key) if asset_key else None
    photo = workspace.map_photo_bytes(asset_key) if preparation['preparation']['manifest_draft'].get('map_media') else None
    adaptation = workspace.adaptation(preparation['preparation']['adaptation_key'])
    return build(preparation, asset_record=assets, photo_data=photo, adaptation_record=adaptation)


def write_new(destination, data):
    """Publish verified bytes atomically without overwriting an earlier export."""
    destination = Path(destination).absolute()
    _require(destination.suffix.lower() == '.zip' and destination.parent.is_dir() and not destination.exists(), 'Informe um novo ZIP em uma pasta existente')
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, suffix='.zip.tmp', delete=False) as stream:
            staged = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(staged, destination)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
