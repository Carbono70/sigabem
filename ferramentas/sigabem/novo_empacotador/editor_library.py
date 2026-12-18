"""Read-only Editor version bridge. Never instantiate the Editor's Store."""
from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import contextmanager
from .config import ConfigurationError, digest


def file_sha256(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024), b''):
            result.update(chunk)
    return result.hexdigest()


def configured_editor_directory(project_root):
    root = Path(project_root).resolve()
    path = root/'ferramentas/sigabem/hub/config.json'
    config = json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else {}
    if config.get('paths', {}).get('editor'):
        return (path.parent/config['paths']['editor']).resolve()
    if config.get('data_root'):
        return (path.parent/config['data_root']/'editor').resolve()
    return root/'ferramentas/sigabem/data'


class EditorLibrary:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.database = self.directory/'project.sqlite3'

    def read_media(self, snapshot, checksum):
        """Read only a content hash declared by the frozen snapshot."""
        import re
        if not isinstance(checksum, str) or not re.fullmatch(r'[a-f0-9]{64}', checksum):
            raise ConfigurationError('Hash de mídia inválido')
        rows = [row for row in snapshot.get('media_inventory', []) if row.get('hash') == checksum]
        if len(rows) != 1:
            raise ConfigurationError('Mídia não está identificada de forma única no snapshot')
        size = rows[0].get('size')
        if type(size) is not int or not 0 < size <= 32*1024*1024:
            raise ConfigurationError('Mídia fora do limite local de 32 MiB')
        folder = (self.directory/'media').resolve(); path = (folder/checksum).resolve()
        if not folder.is_relative_to(self.directory) or not path.is_relative_to(folder):
            raise ConfigurationError('Mídia fora da biblioteca configurada do Editor')
        try:
            with path.open('rb') as stream: data = stream.read(32*1024*1024+1)
        except OSError as error:
            raise ConfigurationError('Arquivo de mídia indisponível na biblioteca do Editor') from error
        if len(data) != size or hashlib.sha256(data).hexdigest() != checksum:
            raise ConfigurationError('Bytes da mídia divergem do tamanho ou hash do snapshot')
        return data

    @contextmanager
    def _connect(self, path):
        path = Path(path).resolve()
        if not path.is_relative_to(self.directory) or not path.is_file():
            raise ConfigurationError('Banco do Editor não encontrado na origem configurada')
        conn = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA query_only=ON')
            conn.execute('BEGIN')
            yield conn
        finally:
            conn.close()

    def versions(self):
        try:
            with self._connect(self.database) as conn:
                project = dict(conn.execute('SELECT * FROM project').fetchone())
                backups = [dict(r) for r in conn.execute('SELECT * FROM backups ORDER BY revision DESC, at DESC')]
        except sqlite3.Error as exc:
            raise ConfigurationError('Não foi possível consultar a biblioteca do Editor em leitura') from exc
        rows = [{'id':'current','revision':project['revision'],'name':project['name'],
                 'project_id':project['id'],'available':True,'kind':'current'}]
        for backup in backups:
            if backup['status'] != 'verificado':
                continue
            file = (self.directory/'backups'/backup['path']).resolve()
            available = file.is_relative_to(self.directory/'backups') and file.is_file()
            rows.append({'id':backup['id'],'revision':backup['revision'],'name':project['name'],
                         'project_id':project['id'],'available':available,'kind':'backup',
                         'at':backup['at'],'reason':backup.get('reason','')})
        return {'source':'editor-readonly','project':project,'versions':rows}

    def import_snapshot(self, version_id, expected_revision):
        if type(expected_revision) is not int:
            raise ConfigurationError('Informe a revisão exata escolhida')
        if version_id == 'current':
            return self._read(self.database, expected_revision)
        with self._connect(self.database) as conn:
            project_id = conn.execute('SELECT id FROM project').fetchone()[0]
            row = conn.execute('SELECT * FROM backups WHERE id=?', (version_id,)).fetchone()
            if row is None or row['status'] != 'verificado':
                raise ConfigurationError('Versão não registrada/verificada no Editor')
            backup = dict(row)
        path = (self.directory/'backups'/backup['path']).resolve()
        if not path.is_relative_to(self.directory/'backups') or not path.is_file():
            raise ConfigurationError('Arquivo da versão não está disponível na biblioteca')
        if backup['revision'] != expected_revision:
            raise ConfigurationError('A revisão selecionada difere do registro da biblioteca')
        checksum = file_sha256(path)
        if checksum != backup['checksum']:
            raise ConfigurationError('O checksum da versão antiga não confere')
        result = self._read(path, expected_revision)
        if result['project_id'] != project_id:
            raise ConfigurationError('O arquivo histórico pertence a outro projeto')
        if file_sha256(path) != checksum:
            raise ConfigurationError('Arquivo histórico mudou durante a leitura')
        return result

    def _read(self, path, expected_revision):
        try:
            with self._connect(path) as conn:
                project = dict(conn.execute('SELECT * FROM project').fetchone())
                if project.get('schema_version') != 1:
                    raise ConfigurationError('Esquema do Editor não suportado; nenhuma migração foi executada')
                if project['revision'] != expected_revision:
                    raise ConfigurationError('O mapa mudou desde a escolha. Atualize a lista de versões.')
                records = [dict(row) for row in conn.execute('SELECT * FROM entities ORDER BY id')]
                for row in records:
                    row['data'] = json.loads(row['data'])
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                media = [dict(row) for row in conn.execute('SELECT * FROM media ORDER BY hash')] if 'media' in tables else []
        except sqlite3.Error as exc:
            raise ConfigurationError('Falha ao ler o snapshot nativo do Editor') from exc
        return snapshot_from_records(project, records, media)


def snapshot_from_records(project, records, media=()):
    """Native IDs/relations only; do not expand groups or choose a door."""
    live = {r['id']:r for r in records if not r.get('deleted')}
    nodes = {r['id']:copy.deepcopy(r['data']['coordinate']) for r in live.values()
             if r.get('kind') == 'node' and 'coordinate' in r['data']}
    segments, points, localities, services, issues = [], {}, [], [], []
    for row in live.values():
        data = row['data']
        if row.get('kind') == 'feature' and data.get('type') == 'route' and data.get('geometry',{}).get('type') == 'LineString':
            segments.append({**copy.deepcopy(data),'id':row['id'],'rev':row.get('rev')})
        elif row.get('kind') == 'source' and data.get('type') == 'locality_record':
            localities.append({**copy.deepcopy(data),'id':row['id'],'rev':row.get('rev')})
        elif row.get('kind') == 'feature' and data.get('geometry',{}).get('type') == 'Point':
            points[row['id']] = row
    native = {r['id']:r for r in localities}
    for row in live.values():
        data = row['data']
        if row.get('kind') != 'relation' or data.get('type') != 'access_service':
            continue
        service = {**copy.deepcopy(data),'id':row['id'],'rev':row.get('rev')}
        services.append(service)
        if data.get('from') not in points or data.get('to') not in native:
            issues.append({'code':'access_service_target_missing','relation_id':row['id']})
    pois = []
    for identifier, row in sorted(points.items()):
        data = row['data']
        relations = [r for r in services if r.get('from') == identifier]
        if not relations and data.get('poi_origin') is not True and data.get('poi_destination') is not True:
            continue
        accepted = []
        for relation in relations:
            if relation.get('review_status') != 'confirmed' or relation.get('to') not in native or relation.get('mode') not in {'direct','own_external_access','building_access'}:
                continue
            if relation['mode'] == 'building_access':
                parent = relation.get('via_building_id')
                unit = native[relation['to']]
                linked = unit.get('building_locality_id') == parent or any(
                    r.get('kind') == 'relation' and r['data'].get('type') == 'associated_building'
                    and r['data'].get('from') == relation['to'] and r['data'].get('to') == parent
                    and r['data'].get('review_status') == 'confirmed' for r in live.values())
                if parent not in native or native[parent].get('locality_type') != 'building' or not linked or not any(
                    r.get('from') == identifier and r.get('to') == parent and r.get('review_status') == 'confirmed'
                    and r.get('mode') in {'direct','own_external_access'} for r in services):
                    continue
            accepted.append(relation)
        served = sorted({r['to'] for r in accepted})
        for relation in relations:
            if relation not in accepted:
                issues.append({'code':'access_service_not_verified','relation_id':relation['id'],'access_id':identifier})
        enabled = data.get('navigation_enabled')
        active = True if enabled is True or enabled == 'enabled' else False if enabled is False or enabled == 'disabled' else data.get('active') if enabled is None and type(data.get('active')) is bool else None
        node = data.get('navigation_node_id') or data.get('node_id')
        if node not in nodes:
            issues.append({'code':'access_native_node_missing','access_id':identifier})
        point = {'id':identifier,'name':data.get('name') or identifier,'rev':row.get('rev'),
                 'source_node_id':node,'coordinates':copy.deepcopy(data['geometry']['coordinates']),
                 'origin':data.get('poi_origin'),'destination':data.get('poi_destination'),'active':active,
                 'access_availability':data.get('access_availability','unknown'),
                 'served_locality_ids':served,'access_service_ids':[r['id'] for r in accepted],
                 'source_metadata':copy.deepcopy(data)}
        if len(served) == 1:
            point['locality_id'] = served[0]
        if active is None:
            issues.append({'code':'access_navigation_not_verified','access_id':identifier})
        if point['access_availability'] == 'unknown':
            issues.append({'code':'access_availability_not_verified','access_id':identifier})
        pois.append(point)
    result = {'project_id':project['id'],'project_name':project['name'],'revision':project['revision'],
              'nodes':nodes,'segments':segments,'pois':pois,'localities':localities,
              'access_services':services,'import_issues':issues,
              'locality_relations':[{**copy.deepcopy(r['data']),'id':r['id']} for r in live.values()
                   if r.get('kind') == 'relation' and r['data'].get('type') in {'associated_building','part_of'}],
              'editor_project':copy.deepcopy(project),'editor_records':copy.deepcopy(records),
              'media_inventory':copy.deepcopy(list(media)),
              'source_contract':'sigabem.editor-map-readonly/1'}
    result['source_records_sha256'] = digest({'project':project,'records':records,'media':list(media)})
    return result
