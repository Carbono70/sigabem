"""Mapa de acessibilidade do Gragoatá. Local HTTP application, SQLite authority.

No application endpoint contacts the source Cartógrafo. Requires Python >=3.10.
"""
from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import io
import json
import math
import mimetypes
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time
import uuid
import zipfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
from fieldwork import Fieldwork, FieldError
from tactile_record import SCHEMA as TACTILE_RECORD_SCHEMA

ROOT = Path(__file__).resolve().parent
SCHEMA_VERSION = 1
KINDS = {'layer', 'feature', 'label', 'photo', 'node', 'relation', 'layout', 'catalog', 'source'}
ROUTE_FILTERS = [('caminho','Caminho','caminho'),('tatil','Caminho tátil','piso_tatil'),('acessivel','Caminho acessível','acessivel'),('rua','Rua','rua'),('faixa','Faixa de pedestre','faixa_pedestre'),('rampa','Rampa','rampa'),('escada','Escada','escada')]

def now(): return datetime.now(timezone.utc).isoformat(timespec='milliseconds')
def uid(): return str(uuid.uuid4())
def dumps(x): return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
def sha(data): return hashlib.sha256(data).hexdigest()
def web_version():
    files=sorted(p for p in (ROOT/'web').iterdir() if p.is_file() and p.suffix in {'.html','.js','.css'})
    return sha(dumps([(p.name,p.stat().st_size,p.stat().st_mtime_ns) for p in files]).encode())[:16]
def file_sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

class Problem(Exception):
    def __init__(self, message, status=400, **extra):
        super().__init__(message); self.status=status; self.extra=extra

class ClosingConnection(sqlite3.Connection):
    def __exit__(self,*args):
        try:return super().__exit__(*args)
        finally:self.close()

def geometry_check(g):
    if not isinstance(g,dict): raise Problem('Geometria ausente.')
    typ=g.get('type')
    if typ=='GeometryCollection':
        for item in g.get('geometries',[]): geometry_check(item)
        return
    depths={'Point':0,'MultiPoint':1,'LineString':1,'MultiLineString':2,'Polygon':2,'MultiPolygon':3}
    if typ not in depths: raise Problem('Tipo geométrico não suportado: '+str(typ))
    def walk(c,n):
        if not isinstance(c,list): raise Problem('Coordenadas inválidas.')
        if n:
            if not c: raise Problem('Geometria vazia.')
            for x in c: walk(x,n-1)
        elif len(c)<2 or any(not isinstance(x,(int,float)) or isinstance(x,bool) or not math.isfinite(x) for x in c) or not -180<=c[0]<=180 or not -90<=c[1]<=90:
            raise Problem('Coordenadas devem ser longitude/latitude em WGS84 (EPSG:4326).')
    coords=g.get('coordinates'); walk(coords,depths[typ])
    lines=([coords] if typ=='LineString' else coords if typ=='MultiLineString' else [])
    if any(len(line)<2 for line in lines): raise Problem('Uma linha precisa de dois pontos.')
    polygons=[coords] if typ=='Polygon' else coords if typ=='MultiPolygon' else []
    for polygon in polygons:
        for ring in polygon:
            if len(ring)<4 or ring[0]!=ring[-1]: raise Problem('Anéis de polígonos precisam estar fechados e ter pelo menos quatro posições.')

def initial_layers():
    result=[]
    def add(id,name,parent=None,type='group',**kw):
        result.append({'id':id,'kind':'layer','layer_id':None,'data':dict(name=name,parent=parent,type=type,visible=True,opacity=1,locked=False,order=len(result),**kw)})
    add('fundos','Fundos');add('ortofoto','Ortofoto','fundos','raster');add('fotomosaico','Fotomosaico','fundos','raster')
    add('limite','Limite do Campus','fundos','polygon',protected=True)
    add('observacoes','Observações e notas');add('fotos-campo','Fotos de campo','observacoes','photo')
    add('poi','Pontos de interesse');add('poi-simbolos','Símbolos','poi','point');add('poi-fotos','Fotos','poi','photo');add('poi-legendas','Legendas','poi','label')
    add('edificacoes','Edificações');add('edificacoes-contornos','Contornos','edificacoes','polygon');add('edificacoes-legendas','Legendas','edificacoes','label')
    add('rotas','Rotas',type='route')
    for id,name,prop in ROUTE_FILTERS: add('rotas-'+id,name,'rotas','filter',filter=prop)
    add('quadrícula','Quadrícula',type='grid');result[-1]['data']['visible']=False
    return result

class Store:
    def __init__(self, root=ROOT/'data'):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.media=self.root/'media';self.media.mkdir(exist_ok=True)
        self.backup_dir=self.root/'backups';self.backup_dir.mkdir(exist_ok=True)
        self.path=self.root/'project.sqlite3';self.lock=threading.RLock();self.backup_lock=threading.RLock()
        self.backup_checksums={}
        self.initialize()
    def connect(self):
        db=sqlite3.connect(self.path,timeout=30,isolation_level=None,factory=ClosingConnection)
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA busy_timeout=30000');db.execute('PRAGMA synchronous=FULL')
        return db
    def initialize(self):
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript('''
            CREATE TABLE IF NOT EXISTS project(id TEXT PRIMARY KEY,name TEXT NOT NULL,revision INTEGER NOT NULL,created TEXT NOT NULL,schema_version INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS entities(id TEXT PRIMARY KEY,kind TEXT NOT NULL,layer_id TEXT,rev INTEGER NOT NULL,deleted INTEGER NOT NULL DEFAULT 0,data TEXT NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS entities_layer ON entities(layer_id,deleted);
            CREATE INDEX IF NOT EXISTS entities_kind ON entities(kind,deleted);
            CREATE TABLE IF NOT EXISTS operations(seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE NOT NULL,actor TEXT NOT NULL,session TEXT NOT NULL,description TEXT NOT NULL,at TEXT NOT NULL,revision INTEGER NOT NULL,changes TEXT NOT NULL,undo_of TEXT,redo_of TEXT);
            CREATE TABLE IF NOT EXISTS conflicts(id TEXT PRIMARY KEY,at TEXT NOT NULL,operation TEXT NOT NULL,current TEXT NOT NULL,resolved INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS backups(id TEXT PRIMARY KEY,at TEXT NOT NULL,reason TEXT NOT NULL,path TEXT NOT NULL,checksum TEXT NOT NULL,size INTEGER NOT NULL,count INTEGER NOT NULL,revision INTEGER NOT NULL,status TEXT NOT NULL,verified TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS media(hash TEXT PRIMARY KEY,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS counters(name TEXT PRIMARY KEY,value INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS provenance(id TEXT PRIMARY KEY,payload TEXT NOT NULL,at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS restore_tests(id TEXT PRIMARY KEY,backup_id TEXT NOT NULL,at TEXT NOT NULL,result TEXT NOT NULL);
            CREATE VIEW IF NOT EXISTS layers AS SELECT * FROM entities WHERE kind='layer';
            CREATE VIEW IF NOT EXISTS features AS SELECT * FROM entities WHERE kind='feature';
            CREATE VIEW IF NOT EXISTS labels AS SELECT * FROM entities WHERE kind='label';
            CREATE VIEW IF NOT EXISTS photos AS SELECT * FROM entities WHERE kind='photo';
            CREATE VIEW IF NOT EXISTS route_nodes AS SELECT * FROM entities WHERE kind='node';
            CREATE VIEW IF NOT EXISTS feature_relations AS SELECT * FROM entities WHERE kind='relation';
            CREATE VIEW IF NOT EXISTS trash AS SELECT * FROM entities WHERE deleted=1;
            CREATE VIEW IF NOT EXISTS route_segments AS SELECT * FROM entities WHERE kind='feature' AND json_extract(data,'$.type')='route';
            ''')
            if not db.execute('SELECT 1 FROM project').fetchone():
                db.execute('BEGIN IMMEDIATE')
                db.execute('INSERT INTO project VALUES(?,?,?,?,?)',(uid(),'Mapa de acessibilidade do Gragoatá',0,now(),SCHEMA_VERSION))
                seed=initial_layers()+[
                    {'id':'catalog-piso','kind':'catalog','data':{'name':'Piso','values':['Não informado','Concreto','Asfalto','Bloco intertravado','Pedra','Cerâmica','Madeira','Solo natural','Brita/cascalho','Outro']}},
                    {'id':'catalog-estado','kind':'catalog','data':{'name':'Estado','values':['Não avaliado','Bom','Regular','Ruim','Intransitável']}},
                    {'id':'layout-main','kind':'layout','data':{'gridLegend':[.78,.8],'toolbar':[.5,.02],'toolbarMode':'horizontal','snap':True,'snapTolerance':12}},
                ]
                for item in seed: db.execute('INSERT INTO entities VALUES(?,?,?,?,?,?,?,?)',(item['id'],item['kind'],item.get('layer_id'),1,0,dumps(item['data']),now(),now()))
                db.execute("INSERT INTO counters VALUES('route',0)");db.commit()
    @staticmethod
    def entity(row):
        if row is None:return None
        d=dict(row);d['data']=json.loads(d['data']);d['deleted']=bool(d['deleted']);return d
    def state(self, all=False, *, include_repository=True):
        with self.connect() as db:
            db.execute('BEGIN')
            project=dict(db.execute('SELECT * FROM project').fetchone())
            # The map UI loads repository details through its dedicated endpoint.
            # Internal callers, backups and exports retain the complete state.
            clauses=[] if all else ['deleted=0']
            if not include_repository:
                clauses.append("COALESCE(json_extract(data,'$.type'),'') != 'media_repository'")
            query='SELECT * FROM entities'+(' WHERE '+' AND '.join(clauses) if clauses else '')
            return {'project':project,'entities':[self.entity(r) for r in db.execute(query)],
                    'capabilities':[TACTILE_RECORD_SCHEMA],
                    'adjustments':self.adjustment_info(db,project['revision']),
                    'backups':[dict(r) for r in db.execute('SELECT * FROM backups ORDER BY at DESC LIMIT 50')],
                    'conflicts':[dict(r) for r in db.execute('SELECT id,at FROM conflicts WHERE resolved=0')],
                    'backup_error':getattr(self,'backup_error',None),
                    'restore_tests':[dict(r) for r in db.execute('SELECT * FROM restore_tests ORDER BY at DESC LIMIT 5')]}
    def adjustment_info(self,db,revision):
        """Derived history index only: never changes entities or their revisions."""
        cached=getattr(self,'_adjustment_cache',None)
        if cached and cached[0]==revision:return cached[1]
        candidates={r['id'] for r in db.execute("SELECT id FROM entities WHERE deleted=0 AND json_extract(data,'$.type')='route' AND json_extract(data,'$.status')='proposto por IA'")}
        edited=set()
        for row in db.execute('SELECT actor,session,changes FROM operations ORDER BY seq'):
            actor=(row['actor'] or '').casefold();session=(row['session'] or '').casefold()
            if actor.startswith(('ia','migração','configuração')) or session.startswith(('codex','migration','ia-','system')):continue
            for change in json.loads(row['changes']):
                old=change.get('before');new=change.get('after')
                if not new or new['id'] not in candidates:continue
                if old and old['data']!=new['data']:edited.add(new['id'])
                elif not old and new['data'].get('parent_segment'):edited.add(new['id'])
        result={'ai_untouched':sorted(candidates-edited)}
        self._adjustment_cache=(revision,result)
        return result
    def validate(self,e,all_entities,previous=None,restore=False):
        if e['kind'] not in KINDS:raise Problem('Tipo de registro desconhecido.')
        d=e['data']
        if not isinstance(d,dict):raise Problem('Metadados inválidos.')
        if e['deleted']:return
        if 'connection_semantics' in d:
            sem=d['connection_semantics']
            if e['kind']!='node' or not isinstance(sem,dict):raise Problem('Semântica de conexão exige nó do grafo.')
            if sem.get('topology_role')!='graph_connection' or sem.get('physical_reference') not in {'none_declared','unknown','confirmed'} or sem.get('instruction_policy')!='route_dependent':raise Problem('Semântica de conexão inválida.')
            if not isinstance(sem.get('evidence'),str) or not sem['evidence'].strip():raise Problem('Conexão exige evidência editorial.')
            if sem['physical_reference']=='confirmed' and not sem.get('physical_reference_ids'):raise Problem('Referência física confirmada exige identificação explícita.')
        if d.get('type')=='orientation_transition':
            from orientation_transitions import validate
            if e['kind']!='source':raise Problem('Transição deve ser registro de fonte.')
            validate(d,all_entities,Problem)
        if d.get('type')=='navigation_text':
            from campus_app.preparador.navigation_texts import validate_record,CONTRACT
            try:validate_record(d.get('record'))
            except ValueError as error:raise Problem(str(error))
            record=d['record'];target=all_entities.get(record['target_id'])
            if d.get('contract_version')!=CONTRACT or e['id']!=record['id']:raise Problem('Contrato ou identidade do texto-base inválidos.')
            if e['kind']!='source' or not target or target['deleted']:raise Problem('Texto-base exige fonte e alvo existente no mapa.')
            if record['target_type'] not in {'locality','unit','access'}:raise Problem('Texto do mapa deve pertencer a localidade, unidade ou acesso.')
            if record['target_type']=='access' and (target['kind']!='feature' or target['data'].get('geometry',{}).get('type')!='Point'):raise Problem('Texto de acesso exige um ponto de acesso existente.')
        if d.get('type')=='tactile_segment_record':
            from tactile_record import validate
            if e['kind']!='source':raise Problem('Ficha tátil deve ser um registro de fonte.')
            validate(d,Problem)
        if 'flood_prone' in d and d['flood_prone'] is not None and not isinstance(d['flood_prone'],bool):raise Problem('Sujeito a alagamento deve ser sim, não ou não informado.')
        if 'step_count' in d and (type(d['step_count']) is not int or not 1<=d['step_count']<=10000):raise Problem('Quantidade de degraus deve ser um inteiro de 1 a 10000, ou ausente quando não informada.')
        if 'tactile_defect' in d and type(d['tactile_defect']) is not bool:raise Problem('Defeito tátil deve ser sim, não ou ausente quando não informado.')
        for field in ('floor_condition','tactile_condition'):
            if field in d and (not isinstance(d[field],str) or len(d[field])>2000):raise Problem('Condição do piso/blocos deve ser texto de até 2000 caracteres.')
        from warning_paving import validate as validate_warning_paving
        validate_warning_paving(d,all_entities,Problem)
        for key in ['navigation_node_id','junction_node_id','canonical_node_id']:
            if d.get(key):
                target=all_entities.get(d[key])
                if not target or target['deleted'] or target['kind']!='node':raise Problem('Vínculo topológico aponta para nó inexistente: '+key)
        if d.get('junction_node_id') and d.get('geometry',{}).get('coordinates')!=all_entities[d['junction_node_id']]['data']['coordinate']:
            raise Problem('Alerta deve acompanhar seu nó de junção.')
        if e['kind']=='layer':
            parent=d.get('parent');seen={e['id']}
            while parent:
                if parent in seen: raise Problem('A árvore de camadas não pode conter ciclos.')
                seen.add(parent);p=all_entities.get(parent)
                if not p or p['kind']!='layer' or p['deleted']:raise Problem('Camada pai inexistente ou removida.')
                parent=p['data'].get('parent')
        if e['kind'] in {'feature','label','photo'}:
            layer=all_entities.get(e['layer_id'])
            if not layer or layer['kind']!='layer' or layer['deleted']:raise Problem('Camada de destino inexistente ou removida.')
            if layer['data'].get('type') in {'group','filter','grid','raster'}:raise Problem('Este tipo de camada não recebe objetos diretamente.')
            geometry_check(d.get('geometry'))
            if e['kind']=='label' and d['geometry']['type']!='Point':raise Problem('Uma legenda deve ter posição pontual própria.')
            if d.get('type')=='route':
                from vehicle_conditions import validate as validate_vehicle_conditions
                validate_vehicle_conditions(d,Problem)
                if e['layer_id']!='rotas' or d['geometry']['type']!='LineString':raise Problem('Segmentos devem estar na camada autoritativa Rotas.')
                if d.get('status','proposto pela coordenação') not in ['proposto pela coordenação','proposto por IA','validado']:raise Problem('Status de validação inválido.')
                if d.get('number_namespace','route') not in ['route','road']:raise Problem('Série de numeração inválida.')
                if d.get('rua') and d.get('piso_tatil'):raise Problem('Rua e piso tátil são características incompatíveis.')
                # Optional field observations: never applied to the geometry.
                for key in ['measured_length_m','measured_azimuth_deg','tactile_block_count','compass_azimuth_deg','measured_magnetic_azimuth_deg','magnetic_declination_deg']:
                    value=d.get(key)
                    if value is None:continue
                    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise Problem('Medição numérica inválida: '+key)
                    if key=='measured_length_m' and value<=0:raise Problem('O comprimento medido deve ser maior que zero.')
                    if key=='tactile_block_count' and (value<0 or value!=int(value) or value>9007199254740991):raise Problem('A quantidade de blocos deve ser um inteiro não negativo.')
                if d.get('compass_reference') is not None and d['compass_reference'] not in ['magnetic','geographic']:raise Problem('Referência de bússola inválida.')
                if d.get('compass_date') is not None:
                    try:datetime.strptime(d['compass_date'],'%Y-%m-%d')
                    except (TypeError,ValueError):raise Problem('Data da bússola inválida.')
                if d.get('compass_location') is not None:geometry_check({'type':'Point','coordinates':d['compass_location']})
                for ix,key in [(0,'nodeA'),(-1,'nodeB')]:
                    if d.get(key):
                        node=all_entities.get(d[key])
                        if not node or node['deleted'] or node['kind']!='node':raise Problem('Cruzamento compartilhado inexistente.')
                        if d['geometry']['coordinates'][ix]!=node['data']['coordinate']:raise Problem('Extremo deve acompanhar o cruzamento compartilhado.')
            if layer['data'].get('purpose')=='tactile_alert':
                if e['kind']!='feature' or d.get('type')!='point' or d['geometry']['type']!='Point' or d.get('symbol')!='tactile_alert':raise Problem('Subcamadas de alerta tátil recebem apenas pontos de alerta.')
                if d.get('alert_kind')!=layer['data'].get('alert_kind'):raise Problem('Tipo de alerta incompatível com a subcamada.')
                if d.get('arranjo') not in ['Não informado','1','1x3','L','2x2','2x3','A','T','3x3','+','Outro']:raise Problem('Arranjo de alerta inválido.')
                if d.get('estado') not in ['Não avaliado','Bom','Regular','Ruim','Intransitável']:raise Problem('Estado do alerta inválido.')
                color=d.get('style',{}).get('color','')
                if not isinstance(color,str) or len(color)!=7 or not color.startswith('#') or any(ch not in '0123456789abcdefABCDEF' for ch in color[1:]):raise Problem('Cor do alerta inválida.')
            h=d.get('media_hash')
            if h and (not isinstance(h,str) or len(h)!=64 or not (self.media/h).is_file()):raise Problem('Arquivo de mídia não disponível nesta instalação.')
        if e['kind']=='node':geometry_check({'type':'Point','coordinates':d.get('coordinate')})
        if e['kind']=='relation':
            for key in ['from','to']:
                target=all_entities.get(d.get(key))
                if not target or target['deleted']:raise Problem('Relação aponta para objeto inexistente.')
        if e['kind'] in {'label','photo'} and d.get('feature_id'):
            target=all_entities.get(d['feature_id'])
            if not target or target['deleted']:raise Problem('Objeto associado inexistente.')
    def operate(self,op,restore=False):
        if not op.get('id'):raise Problem('Operação precisa de identificador.')
        changes=op.get('changes',[])
        if not isinstance(changes,list) or not changes:raise Problem('Operação vazia.')
        if len(changes)>100000:raise Problem('Operação excede o limite de objetos.')
        if len({c.get('id') for c in changes})!=len(changes):raise Problem('Objeto repetido na mesma operação.')
        with self.lock, self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            oldop=db.execute('SELECT * FROM operations WHERE id=?',(op['id'],)).fetchone()
            if oldop:return {'ok':True,'duplicate':True,'revision':oldop['revision'],'operation_id':op['id']}
            project=dict(db.execute('SELECT * FROM project').fetchone())
            current={r['id']:self.entity(r) for r in db.execute('SELECT * FROM entities')}
            if not restore and not op.get('undo_of'):
                from warning_paving import expand as expand_warning_paving
                changes=expand_warning_paving(changes,current,Problem)
                from topology_guard import expand
                changes=expand(changes,current,Problem)
            conflicts=[]
            if op.get('expected_project_revision') is not None and op['expected_project_revision']!=project['revision']:
                conflicts.append({'scope':'project','revision':project['revision']})
            for c in changes:
                old=current.get(c.get('id'))
                if (old and c.get('expected_rev')!=old['rev']) or (not old and c.get('expected_rev') not in [None,0]):conflicts.append({'id':c.get('id'),'current':old})
            if conflicts:
                cid=uid();db.execute('INSERT INTO conflicts VALUES(?,?,?,?,0)',(cid,now(),dumps(op),dumps(conflicts)));db.commit()
                raise Problem('Conflito detectado. Sua proposta e o estado atual foram preservados.',409,conflict_id=cid,conflicts=conflicts)
            merged=copy.deepcopy(current);log=[];revision=project['revision']+1;at=now()
            for c in changes:
                id=c.get('id')
                if not isinstance(id,str) or not id or len(id)>180:raise Problem('Identificador inválido.')
                old=current.get(id)
                e={'id':id,'kind':c.get('kind',old['kind'] if old else None),'layer_id':c.get('layer_id',old['layer_id'] if old else None),'rev':(old['rev'] if old else 0)+1,'deleted':bool(c.get('deleted',False)),'data':copy.deepcopy(c.get('data',old['data'] if old else {})),'created':old['created'] if old else c.get('created',at),'updated':at}
                if old and e['kind']!=old['kind']:raise Problem('O tipo de um identificador não pode mudar.')
                if not restore and old and old['kind']=='layer' and e['deleted'] and old['data'].get('protected'):raise Problem('Esta camada está protegida contra remoção.')
                if not restore:
                    layer_id=old['layer_id'] if old else e['layer_id']
                    visited=set()
                    while layer_id and layer_id not in visited:
                        visited.add(layer_id);layer=current.get(layer_id)
                        if not layer:break
                        if layer['data'].get('locked'):raise Problem('A camada está bloqueada. Desbloqueie antes de editar.')
                        layer_id=layer['data'].get('parent')
                if e['kind']=='feature' and e['data'].get('type')=='route':
                    d=e['data']
                    # Reduce field orientation only on ordinary saves, preserving exact undo/restore.
                    angle=d.get('measured_azimuth_deg')
                    if not restore and isinstance(angle,(int,float)) and not isinstance(angle,bool) and math.isfinite(angle) and (not old or angle!=old['data'].get('measured_azimuth_deg')):
                        angle=angle%180
                        d['measured_azimuth_deg']=angle-180 if angle>90 else angle
                    # Explicit namespaces preserve every legacy segment number.
                    # Copies/splits retain their series; new streets use a separate counter.
                    if old and old['data'].get('number_namespace'):
                        d.setdefault('number_namespace',old['data']['number_namespace'])
                    if not old:
                        if d.get('number') is None and d.get('rua'):
                            d.setdefault('number_namespace','road')
                        namespace=d.get('number_namespace','route')
                        if namespace not in ['route','road']:raise Problem('Série de numeração inválida.')
                        db.execute('INSERT OR IGNORE INTO counters(name,value) VALUES(?,0)',(namespace,))
                        if d.get('number') is None:
                            db.execute('UPDATE counters SET value=value+1 WHERE name=?',(namespace,));d['number']=db.execute('SELECT value FROM counters WHERE name=?',(namespace,)).fetchone()[0]
                        else: db.execute('UPDATE counters SET value=MAX(value,?) WHERE name=?',(int(d['number']),namespace))
                    elif d.get('number') is not None:
                        # Explicit renumbering/reclassification also reserves its number.
                        # Otherwise the next new feature could reuse the transferred ID.
                        namespace=d.get('number_namespace','route')
                        if namespace not in ['route','road']:raise Problem('Série de numeração inválida.')
                        db.execute('INSERT OR IGNORE INTO counters(name,value) VALUES(?,0)',(namespace,))
                        db.execute('UPDATE counters SET value=MAX(value,?) WHERE name=?',(int(d['number']),namespace))
                    if old and old['data'].get('status')=='validado' and old['data']!=d and not op.get('ack_validated') and not restore:raise Problem('Este segmento foi validado. Confirme a criação de uma nova revisão.',422,validated=True)
                    if not old:
                        d.setdefault('status_by',op.get('actor','Ricardo'));d.setdefault('status_at',at)
                    elif not restore and d.get('status')!=old['data'].get('status'):
                        d['status_by']=op.get('actor','Ricardo');d['status_at']=at
                merged[id]=e;log.append({'before':old,'after':e})
            if not restore and not op.get('undo_of'):
                from vehicle_crossing_rules import expand_log as expand_vehicle_rules
                expand_vehicle_rules(log,current,merged,revision,at)
                from vehicle_conditions import validate_change as validate_vehicle_conditions_change
                for item in log:validate_vehicle_conditions_change(item['before'],item['after'],Problem)
            # Validate the final relational state, not partially applied changes.
            from locality_records import validate_state as validate_localities
            validate_localities(merged, Problem)
            if not restore:
                from orientation_transitions import validate_changes as validate_transitions
                validate_transitions(log, merged, Problem)
            if not restore and not op.get('undo_of'):
                for item in log:
                    e=item['after'];layer=merged.get(e['layer_id']);d=e['data']
                    if not e['deleted'] and e['kind']=='feature' and d.get('geometry',{}).get('type') in {'Polygon','MultiPolygon'} and layer and layer['data'].get('purpose')=='parking':
                        style=d.setdefault('style',{})
                        if not style.get('fill'):style['fill']=(item['before'] or {}).get('data',{}).get('style',{}).get('fill') or '#d9d9d9'
            if not restore and not op.get('undo_of'):
                from tactile_record import validate_change
                tactile_versions=set()
                for item in log:
                    validate_change(item['before'],item['after'],current,project,Problem)
                    e=item['after'];d=e['data']
                    if not e['deleted'] and d.get('type')=='tactile_segment_record':
                        key=(d['segment_id'],d['record_version'])
                        if key in tactile_versions:raise Problem('Versão duplicada de ficha tátil no lote.')
                        tactile_versions.add(key)
            for e in merged.values():self.validate(e,merged,restore=restore)
            numbers=[(e['data'].get('number_namespace','route'),e['data'].get('number')) for e in merged.values() if not e['deleted'] and e['kind']=='feature' and e['data'].get('type')=='route']
            if len(numbers)!=len(set(numbers)):raise Problem('Números de segmentos duplicados. Resolva a colisão na prévia de importação.')
            for item in log:
                e=item['after'];db.execute('INSERT INTO entities VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET layer_id=excluded.layer_id,rev=excluded.rev,deleted=excluded.deleted,data=excluded.data,updated=excluded.updated',(e['id'],e['kind'],e['layer_id'],e['rev'],int(e['deleted']),dumps(e['data']),e['created'],e['updated']))
            db.execute('UPDATE project SET revision=?',(revision,))
            db.execute('INSERT INTO operations(id,actor,session,description,at,revision,changes,undo_of,redo_of) VALUES(?,?,?,?,?,?,?,?,?)',(op['id'],op.get('actor','Ricardo'),op.get('session','local'),op.get('description','Editar'),at,revision,dumps(log),op.get('undo_of'),op.get('redo_of')))
            if op.get('resolve_conflict'):db.execute('UPDATE conflicts SET resolved=1 WHERE id=?',(op['resolve_conflict'],))
            db.commit()
            return {'ok':True,'revision':revision,'operation_id':op['id'],'entities':[x['after'] for x in log]}
    def history(self):
        with self.connect() as db:return [{**dict(r),'changes':json.loads(r['changes'])} for r in db.execute('SELECT * FROM operations ORDER BY seq DESC LIMIT 200')]
    def undo(self,req):
        with self.connect() as db:
            row=db.execute('SELECT * FROM operations WHERE id=?',(req['operation_id'],)).fetchone()
        if not row:raise Problem('Operação não encontrada.',404)
        changes=[]
        current={e['id']:e for e in self.state(True)['entities']}
        for item in json.loads(row['changes']):
            old=item['before'];after=item['after']
            actual=current.get(after['id'])
            # Allow successive undo/redo revisions, but never revert another edit.
            expected=actual['rev'] if actual and (actual['data'],actual['deleted'],actual['layer_id'])==(after['data'],after['deleted'],after['layer_id']) else after['rev']
            if old:changes.append({**old,'expected_rev':expected})
            else:changes.append({**after,'deleted':True,'expected_rev':expected})
        return self.operate({'id':req.get('id',uid()),'changes':changes,'description':'Desfazer: '+row['description'],'session':req.get('session','local'),'undo_of':row['id'],'ack_validated':req.get('ack_validated',False)})
    def save_media(self,data,name,mime=None):
        if not data:raise Problem('Arquivo vazio.')
        h=sha(data);path=self.media/h
        with self.lock:
            if not path.exists():
                tmp=self.media/(h+'.'+uid()+'.tmp')
                with open(tmp,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
                if file_sha(tmp)!=h:raise Problem('Falha de integridade do arquivo.',500)
                os.replace(tmp,path)
            elif file_sha(path)!=h:raise Problem('Arquivo existente corrompido; interrompida a gravação.',500)
            with self.connect() as db:db.execute('INSERT OR IGNORE INTO media VALUES(?,?,?,?,?)',(h,Path(name).name,mime or mimetypes.guess_type(name)[0] or 'application/octet-stream',len(data),now()))
        return {'hash':h,'name':Path(name).name,'size':len(data),'url':'/media/'+h}
    def verify_snapshot(self,path,expected=None):
        if expected and file_sha(path)!=expected:raise Problem('Checksum do snapshot divergente.',400)
        db=sqlite3.connect(f'{path.as_uri()}?mode=ro',uri=True)
        try:
            if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise Problem('Snapshot SQLite inválido.')
            if db.execute('PRAGMA foreign_key_check').fetchall():raise Problem('Snapshot com referências inválidas.')
            count=db.execute('SELECT COUNT(*) FROM entities WHERE deleted=0').fetchone()[0]
            project=db.execute('SELECT revision,schema_version FROM project').fetchone()
            if project[1]!=SCHEMA_VERSION:raise Problem('Versão de esquema incompatível.')
            for h,size in db.execute('SELECT hash,size FROM media'):
                p=self.media/h
                if not p.is_file() or p.stat().st_size!=size or file_sha(p)!=h:raise Problem('Mídia ausente ou corrompida: '+h)
            return {'count':count,'revision':project[0]}
        finally:db.close()
    def backup(self,reason='manual'):
        with self.backup_lock:
            id=uid();path=self.backup_dir/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+id[:8]+'.sqlite3')
            with self.connect() as source:
                dest=sqlite3.connect(path)
                try:source.backup(dest)
                finally:dest.close()
            checksum=file_sha(path);result=self.verify_snapshot(path,checksum);at=now()
            entry={'id':id,'at':at,'reason':reason,'path':path.name,'checksum':checksum,'size':path.stat().st_size,'count':result['count'],'revision':result['revision'],'status':'verificado','verified':at}
            (path.with_suffix('.json')).write_text(dumps(entry),encoding='utf-8')
            with self.connect() as db:db.execute('INSERT INTO backups VALUES(:id,:at,:reason,:path,:checksum,:size,:count,:revision,:status,:verified)',entry)
            return entry
    def restore_test(self,backup):
        import tempfile,shutil
        with tempfile.TemporaryDirectory(prefix='gragoata-restore-') as temp:
            path=Path(temp)/'restored.sqlite3';shutil.copyfile(self.backup_dir/backup['path'],path)
            result=self.verify_snapshot(path,backup['checksum'])
        with self.connect() as db:db.execute('INSERT INTO restore_tests VALUES(?,?,?,?)',(uid(),backup['id'],now(),dumps({'ok':True,**result})))
        return result
    def snapshot_entities(self,id):
        with self.connect() as db:row=db.execute('SELECT * FROM backups WHERE id=?',(id,)).fetchone()
        if not row:raise Problem('Backup não encontrado.',404)
        p=self.backup_dir/row['path'];self.verify_snapshot(p,row['checksum'])
        db=sqlite3.connect(f'{p.as_uri()}?mode=ro',uri=True);db.row_factory=sqlite3.Row
        try:return [self.entity(r) for r in db.execute('SELECT * FROM entities')]
        finally:db.close()
    def restore_preview(self,id):
        target={e['id']:e for e in self.snapshot_entities(id)};state=self.state(True);current={e['id']:e for e in state['entities']};changes=[]
        for key in set(target)|set(current):
            old=current.get(key);new=target.get(key)
            if new and (not old or (new['data'],new['deleted'],new['layer_id'])!=(old['data'],old['deleted'],old['layer_id'])):changes.append({**new,'expected_rev':old['rev'] if old else 0})
            elif old and not new and not old['deleted']:changes.append({**old,'deleted':True,'expected_rev':old['rev']})
        return {'backup_id':id,'revision':state['project']['revision'],'count':len(changes),'changes':changes,'summary':[{'id':c['id'],'kind':c['kind'],'action':'remover' if c['deleted'] else 'restaurar'} for c in changes]}
    def restore(self,req):
        preview=self.restore_preview(req['backup_id'])
        if preview['revision']!=req.get('expected_revision'):raise Problem('O projeto mudou desde a prévia. Atualize a comparação.',409)
        if not preview['changes']:return {'ok':True,'unchanged':True}
        checkpoint=self.backup('antes de restaurar '+req['backup_id'])
        result=self.operate({'id':req.get('id',uid()),'description':'Restaurar backup como nova revisão','session':req.get('session','local'),'expected_project_revision':preview['revision'],'changes':preview['changes']},restore=True)
        result['checkpoint']=checkpoint;return result
    def geojson(self,layer_id=None):
        state=self.state();layers={e['id']:e for e in state['entities'] if e['kind']=='layer'}
        descendants={layer_id} if layer_id else set()
        while True:
            expanded=descendants|{id for id,l in layers.items() if l['data'].get('parent') in descendants}
            if expanded==descendants:break
            descendants=expanded
        features=[]
        for e in state['entities']:
            if e['kind'] not in {'feature','label','photo'}:continue
            if layer_id:
                layer=layers.get(layer_id)
                if layer and layer['data'].get('type')=='filter':
                    if e['layer_id'] not in descendants and (e['layer_id']!='rotas' or not e['data'].get(layer['data']['filter'])):continue
                elif layer and layer['data'].get('purpose')=='tactile_interruptions':
                    if e['layer_id'] not in descendants and not (e['data'].get('type')=='route' and e['data'].get('escada')):continue
                elif e['layer_id'] not in descendants:continue
            d=copy.deepcopy(e['data']);g=d.pop('geometry');features.append({'type':'Feature','id':e['id'],'geometry':orient_geometry(g),'properties':{**d,'_gragoata':{k:e[k] for k in ['id','kind','layer_id','rev','created','updated']}}})
        included={f['id'] for f in features};required=set(included)
        records={e['id']:e for e in state['entities']}
        if layer_id:
            # Include only the dependency closure of exported objects. Supporting
            # records live in the extension; the standard features remain filtered.
            changed=True
            while changed:
                before=len(required)
                for id in list(required):
                    d=records[id]['data']
                    required.update(d[k] for k in ['feature_id','nodeA','nodeB','from','to','navigation_node_id','junction_node_id','canonical_node_id','crosswalk_id'] if d.get(k) in records)
                for e in state['entities']:
                    if e['kind']=='relation' and (e['data'].get('from') in required or e['data'].get('to') in required):required.add(e['id'])
                changed=len(required)!=before
            supporting=[records[id] for id in required-included]
            required_layers={records[id]['layer_id'] for id in required if records[id]['layer_id']}
            required_layers.add(layer_id)
            required_layers.update(descendants)
            for id in list(required_layers):
                while id in layers and layers[id]['data'].get('parent'):
                    id=layers[id]['data']['parent'];required_layers.add(id)
            exported_layers=[l for l in layers.values() if l['id'] in required_layers]
        else:
            supporting=[e for e in state['entities'] if e['kind'] in {'relation','node','layout','catalog','source'}];exported_layers=list(layers.values())
        return {'type':'FeatureCollection','name':state['project']['name'],'features':features,'gragoata':{'schema_version':SCHEMA_VERSION,'project':state['project'],'layers':exported_layers,'records':supporting,'map_metadata':__import__('map_metadata').resolved(state),'cover_images':__import__('media_repository').cover_images(state['entities'],self.media),'coordinate_system':'EPSG:4326','metric_crs':'EPSG:31983'}}
    def portable(self,include_media=True,destination=None):
        backup=self.backup('exportação portátil');path=self.backup_dir/backup['path']
        db=sqlite3.connect(f'{path.as_uri()}?mode=ro',uri=True);db.row_factory=sqlite3.Row
        try:
            records=[self.entity(r) for r in db.execute('SELECT * FROM entities')]
            media=[dict(r) for r in db.execute('SELECT * FROM media')]
            project=dict(db.execute('SELECT * FROM project').fetchone())
            operations=[dict(r) for r in db.execute('SELECT * FROM operations')]
        finally:db.close()
        manifest={'format':'gragoata-portable','schema_version':SCHEMA_VERSION,'created':now(),'project':project,'map_metadata':__import__('map_metadata').resolved({'project':project,'entities':records}),'cover_images':__import__('media_repository').cover_images(records,self.media),'count':len(records),'media_included':include_media,'media':media,'crs':'EPSG:4326','metric_crs':'EPSG:31983'}
        members={'manifest.json':dumps(manifest).encode(),'records.json':dumps(records).encode(),'layers.json':dumps([e for e in records if e['kind']=='layer']).encode(),'styles.json':dumps({e['id']:e['data'].get('style',{}) for e in records}).encode(),'relations.json':dumps([e for e in records if e['kind']=='relation']).encode(),'photos.json':dumps([e for e in records if e['kind']=='photo']).encode(),'history.json':dumps(operations).encode(),'database.sqlite3':path.read_bytes()}
        features=[]
        for e in records:
            if e['deleted'] or e['kind'] not in {'feature','label','photo'}:continue
            d=copy.deepcopy(e['data']);g=d.pop('geometry');features.append({'type':'Feature','id':e['id'],'geometry':orient_geometry(g),'properties':{**d,'_gragoata':{k:e[k] for k in ['id','kind','layer_id','rev','created','updated']}}})
        members['data.geojson']=dumps({'type':'FeatureCollection','features':features}).encode()
        checks={name:sha(data) for name,data in members.items()}
        buf=Path(destination) if destination else io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            for name,data in members.items():z.writestr(name,data)
            if include_media:
                for item in media:
                    p=self.media/item['hash']
                    if file_sha(p)!=item['hash']:raise Problem('Integridade de mídia inválida.')
                    name='media/'+item['hash'];z.write(p,name);checks[name]=item['hash']
            z.writestr('checksums.json',dumps(checks))
        result=buf if destination else buf.getvalue()
        with zipfile.ZipFile(buf if destination else io.BytesIO(result)) as z:
            if z.testzip():raise Problem('Falha de verificação do ZIP.',500)
            for name,h in checks.items():
                digest=hashlib.sha256()
                with z.open(name) as f:
                    for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
                if digest.hexdigest()!=h:raise Problem('Falha de checksum do ZIP.',500)
        return result
    def portable_file(self,include_media=True):
        directory=self.root/'exports';directory.mkdir(exist_ok=True)
        path=directory/('gragoata-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uid()[:8]+'.zip')
        return self.portable(include_media,path)
    def decode_import(self,raw,filename):
        if isinstance(raw,Path):
            with raw.open('rb') as f:magic=f.read(2)
        else:magic=raw[:2]
        if magic==b'PK':
            with zipfile.ZipFile(raw if isinstance(raw,Path) else io.BytesIO(raw)) as z:
                if sum(i.file_size for i in z.infolist())>4*1024**3:raise Problem('Pacote descompactado excede 4 GB.')
                if len(z.namelist())!=len(set(z.namelist())):raise Problem('ZIP com entradas duplicadas.')
                checks=json.loads(z.read('checksums.json'))
                if set(z.namelist())!={'checksums.json',*checks.keys()}:raise Problem('Pacote contém arquivos sem checksum.')
                for name,h in checks.items():
                    digest=hashlib.sha256()
                    with z.open(name) as f:
                        for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
                    if digest.hexdigest()!=h:raise Problem('Checksum inválido em '+name)
                manifest=json.loads(z.read('manifest.json'))
                if manifest.get('format')!='gragoata-portable' or manifest.get('schema_version')!=SCHEMA_VERSION:raise Problem('Formato ou versão de pacote incompatível.')
                records=json.loads(z.read('records.json'));medias=[]
                for item in manifest.get('media',[]):
                    name='media/'+item['hash']
                    if name in z.namelist():medias.append((item,{'archive':raw,'entry':name} if isinstance(raw,Path) else z.read(name)))
                    elif not (self.media/item['hash']).exists():raise Problem('O pacote não contém todas as mídias necessárias. Exporte incluindo imagens.')
                return records,medias,{'manifest':manifest,'history':json.loads(z.read('history.json'))}
        obj=json.loads(raw.read_text(encoding='utf-8-sig') if isinstance(raw,Path) else raw.decode('utf-8-sig'))
        if obj.get('crs'):raise Problem('GeoJSON com CRS explícito: converta e declare WGS84 antes de importar (RFC 7946).')
        if obj.get('type')=='Feature':obj={'type':'FeatureCollection','features':[obj]}
        if obj.get('type')!='FeatureCollection':raise Problem('Esperada uma FeatureCollection GeoJSON ou pacote ZIP.')
        extras=obj.get('gragoata',{});records=copy.deepcopy(extras.get('layers',[]))+copy.deepcopy(extras.get('records',[]))
        digest=file_sha(raw) if isinstance(raw,Path) else sha(raw)
        import_layer='import-'+digest[:16]
        if not extras.get('layers'):records.append({'id':import_layer,'kind':'layer','data':{'name':Path(filename).stem,'type':'mixed','visible':True,'opacity':1,'order':100,'locked':False},'deleted':False})
        for index,f in enumerate(obj.get('features',[])):
            geometry_check(f.get('geometry'));d=copy.deepcopy(f.get('properties') or {});meta=d.pop('_gragoata',{})
            id=str(f.get('id') or meta.get('id') or uuid.uuid5(uuid.NAMESPACE_URL,'gragoata:'+digest+':'+str(index)));kind=meta.get('kind','feature')
            records.append({'id':id,'kind':kind,'layer_id':meta.get('layer_id',import_layer),'data':{**d,'geometry':f['geometry']},'deleted':False,'created':meta.get('created',now())})
        return records,[],{'source':filename,'crs':'EPSG:4326'}
    def import_plan(self,raw,filename,mode='merge'):
        records,medias,provenance=self.decode_import(raw,filename)
        digest=file_sha(raw) if isinstance(raw,Path) else sha(raw)
        if len({e['id'] for e in records})!=len(records):raise Problem('Identificadores repetidos no arquivo.')
        state=self.state(True);current={e['id']:e for e in state['entities']};changes=[];collisions=[]
        if mode=='new':
            remap={e['id']:str(uuid.uuid5(uuid.NAMESPACE_URL,digest+':copy:'+e['id'])) for e in records}
            def rewrite(value):
                if isinstance(value,str):return remap.get(value,value)
                if isinstance(value,list):return [rewrite(v) for v in value]
                if isinstance(value,dict):return {k:rewrite(v) for k,v in value.items()}
                return value
            records=rewrite(records)
            for e in records:
                if e['kind']=='feature' and e['data'].get('type')=='route':e['layer_id']='rotas';e['data'].pop('number',None)
                if e['kind']=='layer' and e['data'].get('type')=='route':e['data']['type']='mixed'
        for e in records:
            old=current.get(e['id'])
            if old and (old['data'],old['deleted'],old['layer_id'])==(e['data'],bool(e.get('deleted',False)),e.get('layer_id')):continue
            if old:collisions.append(e['id'])
            changes.append({**e,'expected_rev':old['rev'] if old else 0})
        types={};points=[]
        def collect(x):
            if isinstance(x,list) and len(x)>=2 and isinstance(x[0],(int,float)):points.append(x[:2])
            elif isinstance(x,list):
                for y in x:collect(y)
        for e in records:
            g=e['data'].get('geometry')
            if g:geometry_check(g);types[g['type']]=types.get(g['type'],0)+1;collect(g.get('coordinates',[]))
        bounds=[min(p[0] for p in points),min(p[1] for p in points),max(p[0] for p in points),max(p[1] for p in points)] if points else None
        return {'revision':state['project']['revision'],'count':len(records),'change_count':len(changes),'collisions':collisions,'types':types,'bbox':bounds,'layers':[{'id':e['id'],'name':e['data'].get('name')} for e in records if e['kind']=='layer'],'checksum':digest,'changes':changes},medias,provenance
    def import_apply(self,raw,req):
        plan,medias,provenance=self.import_plan(raw,req.get('filename','import.geojson'),req.get('mode','merge'))
        if plan['revision']!=req.get('expected_revision') or plan['checksum']!=req.get('checksum'):raise Problem('Arquivo ou projeto mudou desde a prévia.',409)
        if plan['collisions'] and not req.get('confirm_collisions'):raise Problem('Confirme explicitamente os identificadores em conflito.')
        checkpoint=self.backup('antes de importar '+req.get('filename','arquivo'))
        for item,data in medias:
            if isinstance(data,dict):
                with zipfile.ZipFile(data['archive']) as z:content=z.read(data['entry'])
            else:content=data
            self.save_media(content,item['name'],item['mime'])
        if not plan['changes']:return {'ok':True,'unchanged':True,'checkpoint':checkpoint}
        result=self.operate({'id':req.get('id',uid()),'description':'Importar '+req.get('filename','arquivo'),'session':req.get('session','local'),'expected_project_revision':plan['revision'],'changes':plan['changes'],'ack_validated':True},restore=True)
        with self.connect() as db:db.execute('INSERT INTO provenance VALUES(?,?,?)',(uid(),dumps(provenance),now()))
        result['checkpoint']=checkpoint;return result
    def backup_available(self,backup):
        path=self.backup_dir/backup['path']
        try:
            stat=path.stat()
            if stat.st_size!=backup['size']:return False
            signature=(stat.st_size,stat.st_mtime_ns,backup['checksum'])
            cached=self.backup_checksums.get(path)
            if cached is None or cached[0]!=signature:
                cached=(signature,file_sha(path)==backup['checksum'])
                self.backup_checksums[path]=cached
            return cached[1]
        except OSError:
            return False
    def scheduler_step(self,interval=1800):
        with self.backup_lock:
            with self.connect() as db:
                db.execute('BEGIN')
                revision=db.execute('SELECT revision FROM project').fetchone()[0]
                backups=db.execute("SELECT * FROM backups WHERE status='verificado' ORDER BY at DESC").fetchall()
                test=db.execute('SELECT at FROM restore_tests ORDER BY at DESC LIMIT 1').fetchone()
            last=next((backup for backup in backups if self.backup_available(backup)),None)
            covered=last is not None and (last['revision']==revision or any(
                backup['revision']==revision and self.backup_available(backup) for backup in backups
            ))
            due=not covered and (last is None or time.time()-datetime.fromisoformat(last['at']).timestamp()>=interval)
            if due:last=self.backup('automático: 30 minutos')
            test_due=not test or time.time()-datetime.fromisoformat(test['at']).timestamp()>=86400
            if last and test_due:self.restore_test(last)
            return due

def orient_geometry(g):
    g=copy.deepcopy(g)
    if g['type']=='GeometryCollection':g['geometries']=[orient_geometry(x) for x in g['geometries']];return g
    polys=[g['coordinates']] if g['type']=='Polygon' else g['coordinates'] if g['type']=='MultiPolygon' else []
    for poly in polys:
        for i,ring in enumerate(poly):
            area=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]))
            if (i==0 and area<0) or (i>0 and area>0):ring.reverse()
    return g

class Handler(BaseHTTPRequestHandler):
    server_version='GragoataLocal/1.0'
    def log_message(self,fmt,*args):
        if args and str(args[1] if len(args)>1 else '').startswith(('4','5')):print(fmt%args,flush=True)
    @property
    def store(self):return self.server.store
    def send(self,data,status=200,mime='application/json; charset=utf-8',filename=None):
        if not isinstance(data,bytes):data=dumps(data).encode('utf-8')
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'self'; base-uri 'self'")
        if filename:self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
        self.end_headers();self.wfile.write(data)
    def check_local(self,write=False):
        host=self.headers.get('Host','')
        if host not in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}:raise Problem('Host não autorizado.',403)
        origin=self.headers.get('Origin')
        if origin and origin not in {'http://'+host}:raise Problem('Origem não autorizada.',403)
        if write and self.headers.get('X-Local-Token')!=self.server.token:raise Problem('Token local inválido. Recarregue a página.',403)
    def send_file(self,path,mime,filename=None):
        self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(path.stat().st_size));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        if filename:self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
        self.end_headers()
        with path.open('rb') as f:
            for chunk in iter(lambda:f.read(1024*1024),b''):self.wfile.write(chunk)
    def do_GET(self):
        try:
            self.check_local();u=urlparse(self.path);q=parse_qs(u.query);path=unquote(u.path)
            if path=='/api/health':return self.send({'app_id':'sigabem-editor','data_path':str(self.store.root)})
            if path=='/api/state':return self.send({**self.store.state(q.get('all',['0'])[0]=='1',include_repository=False),'token':self.server.token,'data_path':str(self.store.root),'app_version':web_version()})
            if path=='/api/history':return self.send(self.store.history())
            if path.startswith('/api/gallery/safe-image/'):
                from gallery_vision import safe_image_for_store
                return self.send_file(safe_image_for_store(self.store,path.rsplit('/',1)[-1]),'image/jpeg')
            if path=='/api/media-repository/covers':return self.send(__import__('media_repository').Repository(self.store).covers())
            if path=='/api/media-repository':
                from media_repository import Repository
                return self.send(Repository(self.store).list())
            if path=='/api/vehicle-crossings':return self.send(__import__('vehicle_crossing_rules').inventory(self.store.state(),f'http://127.0.0.1:{self.server.server_address[1]}'))
            if path=='/api/navigation-texts':return self.send(__import__('editor_navigation_texts').catalog(self.store.state()))
            if path=='/api/packager-readiness':return self.send(__import__('editor_packager_readiness').report(self.store.state()))
            if path=='/api/localities':
                from locality_records import export_state
                return self.send(export_state(self.store.state()))
            if path=='/api/orientation-transitions':
                from orientation_transitions import export_state
                return self.send(export_state(self.store.state()))
            if path=='/api/fieldwork':return self.send(Fieldwork(self.store).list())
            if path=='/api/trash':return self.send([e for e in self.store.state(True)['entities'] if e['deleted']])
            if path=='/api/conflicts/review':return self.send(__import__('conflict_review').analyse(self.store,q.get('id',[''])[0],Problem))
            if path=='/api/conflicts':
                with self.store.connect() as db:rows=[{**dict(r),'operation':json.loads(r['operation']),'current':json.loads(r['current'])} for r in db.execute('SELECT * FROM conflicts WHERE resolved=0')]
                return self.send(rows)
            if path=='/api/map-metadata':return self.send({'project_revision':(snapshot:=self.store.state())['project']['revision'],'map_metadata':__import__('map_metadata').resolved(snapshot)})
            if path=='/api/export/geojson':return self.send(self.store.geojson(q.get('layer',[None])[0]),mime='application/geo+json; charset=utf-8',filename='gragoata.geojson')
            if path=='/api/export/portable':return self.send_file(self.store.portable_file(q.get('media',['1'])[0]!='0'),'application/zip','gragoata-portatil.zip')
            if path.startswith('/media/'):
                h=path.split('/')[-1]
                if len(h)!=64 or any(c not in '0123456789abcdef' for c in h):raise Problem('Arquivo inválido.',404)
                with self.store.connect() as db:row=db.execute('SELECT mime FROM media WHERE hash=?',(h,)).fetchone()
                if not row:raise Problem('Mídia não encontrada.',404)
                return self.send_file(self.store.media/h,row['mime'])
            if path.startswith('/api/'):raise Problem('Recurso inexistente.',404)
            relative='index.html' if path=='/' else path.lstrip('/')
            f=(ROOT/'web'/relative).resolve()
            if not f.is_relative_to(ROOT/'web') or not f.is_file():raise Problem('Arquivo não encontrado.',404)
            return self.send(f.read_bytes(),mime=mimetypes.guess_type(f.name)[0] or 'application/octet-stream')
        except (Problem, FieldError) as e:self.send({'error':str(e),**e.extra},e.status)
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as e:
            import traceback;traceback.print_exc();self.send({'error':str(e)},500)
    def do_POST(self):
        try:
            self.check_local(True);length=int(self.headers.get('Content-Length','0'))
            parsed=urlparse(self.path)
            if parsed.path=='/api/import/upload':
                if length<=0 or length>4*1024**3:raise Problem('O arquivo precisa ter entre 1 byte e 4 GB.',413)
                directory=self.store.root/'staging';directory.mkdir(exist_ok=True);upload_id=uid();path=directory/upload_id
                remaining=length
                with path.open('wb') as f:
                    while remaining:
                        chunk=self.rfile.read(min(1024*1024,remaining))
                        if not chunk:raise Problem('Transferência incompleta.')
                        f.write(chunk);remaining-=len(chunk)
                    f.flush();os.fsync(f.fileno())
                return self.send({'upload_id':upload_id,'checksum':file_sha(path),'size':length})
            if length>1024**3:raise Problem('Arquivo excede 1 GB.',413)
            raw=self.rfile.read(length);path=urlparse(self.path).path
            req=json.loads(raw) if raw else {}
            if path.startswith('/api/media-repository/'):
                from media_repository import Repository
                repository=Repository(self.store)
                if path=='/api/media-repository/covers/scan':
                    if not isinstance(req.get('expected_project_id'),str):raise Problem('Informe o mapa esperado para buscar capas.')
                    return self.send(repository.scan(covers_only=True,expected_project_id=req['expected_project_id'],problem_class=Problem))
                if path=='/api/media-repository/scan':return self.send(repository.scan())
                if path=='/api/media-repository/save':return self.send(repository.save(req))
                if path=='/api/media-repository/transcribe':return self.send(repository.transcribe(req))
            if path.startswith('/api/fieldwork/'):
                field=Fieldwork(self.store)
                if path=='/api/fieldwork/operator':return self.send(field.operator(req))
                if path=='/api/fieldwork/prepare':return self.send(field.prepare(req,req.get('save') is True))
                if path=='/api/fieldwork/targets':return self.send(field.update_targets(req))
                if path=='/api/fieldwork/export':return self.send(field.export(req),mime='application/zip',filename='gragoata-missoes.zip')
                if path=='/api/fieldwork/preview':
                    plan=field.receive_plan(self.import_source(req));plan.pop('changes');plan.pop('media');return self.send(plan)
                if path=='/api/fieldwork/receive':return self.send(field.receive(self.import_source(req),req))
                if path=='/api/fieldwork/review':return self.send(field.review(req))
            if path=='/api/partition/update':
                from partitioning import update
                return self.send(update(self.store,req.get('expected_revision'),Problem))
            if path=='/api/vehicle-crossings/apply':return self.send(__import__('vehicle_crossing_rules').apply(self.store,req.get('expected_project_revision'),Problem))
            if path=='/api/operations':return self.send(self.store.operate(req))
            if path=='/api/vehicle-conditions/prepare':return self.send(__import__('vehicle_conditions').prepare(req,self.store.state(),Problem))
            if path=='/api/navigation-texts/prepare':return self.send(__import__('editor_navigation_texts').prepare(req,self.store.state(),Problem))
            if path=='/api/orientation-transitions/preview':
                from orientation_transitions import preview
                snapshot=self.store.state()
                if req.get('expected_project_revision')!=snapshot['project']['revision']:raise Problem('O mapa mudou; atualize antes de ancorar.',409)
                return self.send(preview(req,snapshot,Problem))
            if path=='/api/undo':return self.send(self.store.undo(req))
            if path=='/api/backup':return self.send(self.store.backup('manual'))
            if path=='/api/backup/test':return self.send(self.store.restore_test(req))
            if path=='/api/restore/preview':return self.send(self.store.restore_preview(req['backup_id']))
            if path=='/api/restore':return self.send(self.store.restore(req))
            if path=='/api/media':return self.send(self.store.save_media(base64.b64decode(req['base64'],validate=True),req['name'],req.get('mime')))
            if path=='/api/import/preview':
                plan,_,_=self.store.import_plan(self.import_source(req),req['filename'],req.get('mode','merge'));plan.pop('changes');return self.send(plan)
            if path=='/api/import':return self.send(self.store.import_apply(self.import_source(req),req))
            if path=='/api/conflicts/prepare':return self.send(__import__('conflict_review').prepare(self.store,req,Problem))
            if path=='/api/conflicts/resolve':
                # Choosing the current version discards no evidence: stored conflict remains.
                with self.store.connect() as db:db.execute('UPDATE conflicts SET resolved=1 WHERE id=?',(req['id'],))
                return self.send({'ok':True})
            if path=='/api/pdf':return self.send(make_pdf(req),mime='application/pdf',filename='mapa-gragoata.pdf')
            raise Problem('Operação inexistente.',404)
        except (Problem, FieldError) as e:self.send({'error':str(e),**e.extra},e.status)
        except (ValueError,KeyError,zipfile.BadZipFile) as e:self.send({'error':'Dados inválidos: '+str(e)},400)
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as e:
            import traceback;traceback.print_exc();self.send({'error':str(e)},500)
    def import_source(self,req):
        if req.get('upload_id'):
            id=req['upload_id']
            try:uuid.UUID(id)
            except ValueError:raise Problem('Identificador de upload inválido.')
            path=self.store.root/'staging'/id
            if not path.is_file():raise Problem('Arquivo de importação não encontrado.',404)
            return path
        return base64.b64decode(req['base64'],validate=True)

def make_pdf(req):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4,landscape
    from reportlab.lib.utils import ImageReader
    size=landscape(A4) if req.get('landscape',True) else A4
    buf=io.BytesIO();c=canvas.Canvas(buf,pagesize=size);c.setTitle('Mapa de acessibilidade do Gragoatá')
    w,h=size;only=req.get('only_map',False);margin=18;top=margin if only else 52
    c.setFillColorRGB(1,1,1);c.rect(0,0,w,h,fill=1,stroke=0)
    if not only:
        if not req.get('for_print',True):c.setFillColorRGB(.06,.13,.2);c.rect(0,h-44,w,44,fill=1,stroke=0);c.setFillColorRGB(1,1,1)
        else:c.setFillColorRGB(.06,.13,.2)
        c.setFont('Helvetica-Bold',15);c.drawString(margin,h-28,'Mapa de acessibilidade do Gragoatá')
    data=base64.b64decode(req['image'].split(',')[-1]);image=ImageReader(io.BytesIO(data));iw,ih=image.getSize()
    maxw=w-margin*2;maxh=h-top-32;scale=min(maxw/iw,maxh/ih);dw,dh=iw*scale,ih*scale;x=(w-dw)/2;y=32+(maxh-dh)/2
    c.drawImage(image,x,y,width=dw,height=dh)
    c.setFillColorRGB(.2,.25,.3);c.setFont('Helvetica',8)
    c.drawString(margin,14,'Criado em '+str(req.get('date',now()))+' | SIRGAS 2000 / UTM 23S | WGS84')
    c.drawRightString(w-margin,14,'Gragoatá · mapa de acessibilidade');c.save();return buf.getvalue()

def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);p.add_argument('--data',type=Path,default=ROOT/'data');p.add_argument('--no-scheduler',action='store_true');args=p.parse_args()
    store=Store(args.data);server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler);server.store=store;server.token=secrets.token_urlsafe(32)
    stop=threading.Event()
    def scheduler():
        while not stop.is_set():
            try:store.scheduler_step();store.backup_error=None
            except Exception as e:
                store.backup_error={'at':now(),'message':str(e)}
                print('ERRO BACKUP: '+str(e),flush=True)
            stop.wait(30)
    if not args.no_scheduler:threading.Thread(target=scheduler,daemon=True).start()
    print(f'Mapa local: http://127.0.0.1:{args.port}\nBanco: {store.path}',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:stop.set();server.server_close()

if __name__=='__main__':main()
