"""Offline field campaigns. Domain records use the existing transactional journal.

Never replace routes while receiving a ZIP. Evidence is immutable; review is a
separate operation with optimistic concurrency and a checkpoint.
"""
import copy
import hashlib
import io
import json
import math
from pathlib import Path, PurePosixPath
import uuid
import zipfile
from datetime import datetime, timezone
from video_tatil.tatil.operator_profile import validate_profile


class FieldError(Exception):
    def __init__(self, message, status=400, **extra):
        super().__init__(message)
        self.status, self.extra = status, extra


def uid(): return str(uuid.uuid4())
def now(): return datetime.now(timezone.utc).isoformat()
def encode(value): return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
def digest(value): return hashlib.sha256(value).hexdigest()
def require(ok, message):
    if not ok: raise FieldError(message)


ANSWERS = {
    'exists': ['yes', 'partial', 'no', 'unknown'],
    'alignment': ['yes', 'adjust', 'unknown'],
    'tactile': ['full', 'partial', 'no', 'unknown'],
    'tactile_condition': ['good', 'damaged', 'blocked', 'unknown'],
    'accessibility': ['clear', 'barriers', 'unknown'],
    'coverage': ['full', 'partial', 'unknown'],
}


def coordinate(value):
    require(isinstance(value, list) and len(value) == 2, 'Posição inválida.')
    require(all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in value), 'Coordenadas inválidas.')
    require(-180 <= value[0] <= 180 and -90 <= value[1] <= 90, 'Use longitude/latitude WGS84.')
    return value


def bearing(a, b):
    x1, y1, x2, y2 = map(math.radians, [*a, *b])
    return (math.degrees(math.atan2(math.sin(x2-x1)*math.cos(y2), math.cos(y1)*math.sin(y2)-math.sin(y1)*math.cos(y2)*math.cos(x2-x1)))+360) % 360


def pack(project_id, kind, files, package_id=None):
    manifest = dict(format='gragoata-field', schema_version=1, kind=kind, project_id=project_id,
                    package_id=package_id or uid(), created_at=now(), checksums={k: digest(v) for k, v in files.items()})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json', encode(manifest))
        for name, value in files.items(): z.writestr(name, value)
    return buf.getvalue()


def unpack(raw):
    if isinstance(raw, Path):
        require(raw.stat().st_size <= 512*1024**2, 'Divida a coleta em pacotes de até 512 MB.')
        source = raw
    else:
        require(len(raw) <= 512*1024**2, 'Divida a coleta em pacotes de até 512 MB.')
        source = io.BytesIO(raw)
    try:
        with zipfile.ZipFile(source) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            names = [i.filename for i in infos]
            require(len(names) <= 12000 and len(names) == len(set(names)), 'ZIP repetido ou grande demais.')
            require(sum(i.file_size for i in infos) <= 768*1024**2, 'ZIP descompactado excede 768 MB.')
            for i in infos:
                p = PurePosixPath(i.filename)
                require(not p.is_absolute() and '..' not in p.parts and '\\' not in i.filename and ':' not in i.filename, 'Caminho inseguro no ZIP.')
                require(not i.flag_bits & 1, 'ZIP criptografado não é suportado.')
            require('manifest.json' in names, 'Manifesto ausente.')
            require(z.getinfo('manifest.json').file_size <= 4*1024**2, 'Manifesto muito grande.')
            manifest = json.loads(z.read('manifest.json'))
            require(isinstance(manifest, dict), 'Manifesto inválido.')
            require(manifest.get('format') == 'gragoata-field' and manifest.get('schema_version') == 1 and manifest.get('kind') == 'results', 'Formato de resultados não suportado.')
            require(isinstance(manifest.get('package_id'), str) and len(manifest['package_id']) <= 100, 'Identificador de pacote inválido.')
            checks = manifest.get('checksums')
            require(isinstance(checks, dict) and set(checks) == set(names)-{'manifest.json'}, 'O manifesto deve listar todos os arquivos.')
            files = {}
            for name in checks:
                content = z.read(name)
                require(digest(content) == checks[name], 'Arquivo danificado: '+name)
                files[name] = content
            require('results.json' in files and len(files['results.json']) <= 16*1024**2, 'Resultados ausentes ou grandes demais.')
            return manifest, json.loads(files['results.json']), files
    except (zipfile.BadZipFile, UnicodeError, json.JSONDecodeError, RuntimeError) as e:
        raise FieldError('Pacote inválido: '+str(e)) from e


class Fieldwork:
    def __init__(self, store): self.store = store

    def snapshot(self):
        state = self.store.state(True)
        return state, {e['id']: e for e in state['entities']}

    def record(self, typ, payload, id=None):
        return dict(id=id or uid(), kind='source', layer_id=None, expected_rev=0, data=dict(field_type=typ, **payload))

    def commit(self, changes, title, revision, **kw):
        return self.store.operate(dict(id=uid(), actor='Coordenação de campo', session='fieldwork',
            description=title, expected_project_revision=revision, changes=changes, **kw))

    def list(self):
        state, entities = self.snapshot()
        records = [e for e in entities.values() if not e['deleted'] and e['kind']=='source' and e['data'].get('field_type')]
        return dict(project=state['project'], records=records)

    def operator(self, req):
        name = str(req.get('name', '')).strip()
        require(0 < len(name) <= 100, 'Informe o nome do operador (até 100 caracteres).')
        state, _ = self.snapshot()
        return self.commit([self.record('operator', dict(name=name))], 'Cadastrar operador de campo', state['project']['revision'])

    def prepare(self, req, save=False):
        state, entities = self.snapshot()
        ids = list(dict.fromkeys(req.get('segment_ids', [])))
        require(0 < len(ids) <= 3000, 'Selecione entre 1 e 3000 segmentos.')
        operators = [entities.get(i) for i in dict.fromkeys(req.get('operator_ids', []))]
        require(operators and all(o and not o['deleted'] and o['data'].get('field_type')=='operator' for o in operators), 'Selecione operadores válidos.')
        mode = req.get('mode', 'both')
        require(mode in ['validate', 'photos', 'both'], 'Modo inválido.')
        size = int(req.get('group_size', 8))
        require(1 <= size <= 100, 'Cada missão deve ter de 1 a 100 segmentos.')
        name = str(req.get('campaign', '')).strip()
        require(0 < len(name) <= 150, 'Informe o nome da campanha.')
        campaign = next((e for e in entities.values() if not e['deleted'] and e['data'].get('field_type')=='campaign' and e['data'].get('name')==name), None)
        campaign_id = campaign['id'] if campaign else uid()
        segments = []
        for id in ids:
            e = entities.get(id)
            require(e and not e['deleted'] and e['kind']=='feature' and e['data'].get('type')=='route', 'Segmento inexistente: '+str(id))
            d = e['data']
            segments.append(dict(id=id, rev=e['rev'], number=('R' if d.get('number_namespace')=='road' else '')+str(d.get('number', '')), geometry=copy.deepcopy(d['geometry']), attributes={k: copy.deepcopy(v) for k, v in d.items() if k!='geometry'}))
        # Deterministic nearest-neighbour ordering; this is a visit order, not a navigable route.
        ordered = [segments.pop(0)]
        while segments:
            end = ordered[-1]['geometry']['coordinates'][-1]
            index = min(range(len(segments)), key=lambda i: sum((a-b)**2 for a,b in zip(end, segments[i]['geometry']['coordinates'][0])))
            ordered.append(segments.pop(index))
        overlaps = [e['data']['mission']['title'] for e in entities.values() if not e['deleted'] and e['data'].get('field_type')=='mission' and e['data']['mission']['campaign_id']==campaign_id and set(ids).intersection(s['id'] for s in e['data']['mission']['segments'])]
        if save: require(not overlaps or req.get('allow_overlap') is True, 'Há segmentos atribuídos nesta campanha. Autorize explicitamente a verificação independente.')
        missions = []
        for start in range(0, len(ordered), size):
            group = ordered[start:start+size]
            operator = operators[(start//size) % len(operators)]
            targets = []
            if mode != 'validate':
                for seg in group:
                    coords = seg['geometry']['coordinates']
                    if req.get('photo_style')=='cardinal':
                        for p in [coords[0], coords[-1]]:
                            same = next((t for t in targets if t['coordinate']==p), None)
                            if same: same['segment_ids'].append(seg['id']); continue
                            targets.append(dict(id=uid(), segment_ids=[seg['id']], coordinate=p, directions=[0,90,180,270], label='Quatro direções — '+seg['number']))
                    else:
                        for p, q, label in [(coords[0],coords[1],'Início'),(coords[-1],coords[-2],'Fim')]:
                            targets.append(dict(id=uid(), segment_ids=[seg['id']], coordinate=p, directions=[round(bearing(p,q),1)], label=label+' do segmento '+seg['number']))
            missions.append(dict(id=uid(), revision=1, campaign_id=campaign_id, campaign_name=name, title=f'{name} · {start//size+1:02}',
                operator=dict(id=operator['id'], name=operator['data']['name']), mode=mode, instructions=str(req.get('instructions',''))[:4000], segments=group, photo_targets=targets))
        if not save: return dict(missions=missions, overlaps=overlaps, revision=state['project']['revision'])
        require(req.get('expected_revision')==state['project']['revision'], 'O mapa mudou desde a prévia. Gere uma nova prévia.')
        changes = [] if campaign else [self.record('campaign', dict(name=name), campaign_id)]
        changes += [self.record('mission', dict(mission=m, exported=False), m['id']) for m in missions]
        result = self.commit(changes, 'Preparar missões de campo: '+name, state['project']['revision'])
        return dict(**result, mission_ids=[m['id'] for m in missions])

    def update_targets(self, req):
        state, entities = self.snapshot()
        e = entities.get(req.get('mission_id'))
        require(e and not e['deleted'] and e['data'].get('field_type')=='mission', 'Missão inexistente.')
        require(not e['data'].get('exported'), 'Missão já exportada: crie outra missão para preservar o pacote entregue.')
        require(req.get('expected_rev')==e['rev'], 'A missão mudou. Reabra o formulário.')
        targets = req.get('photo_targets', [])
        require(isinstance(targets, list) and len(targets)<=1000, 'Lista de alvos inválida.')
        segments = {s['id'] for s in e['data']['mission']['segments']}
        target_ids = set()
        for t in targets:
            require(isinstance(t.get('id'),str) and t['id'] not in target_ids, 'Alvo repetido.')
            target_ids.add(t['id']); coordinate(t.get('coordinate'))
            require(t.get('segment_ids') and set(t['segment_ids'])<=segments, 'Vínculo de alvo inválido.')
            require(t.get('directions') and all(isinstance(d,(int,float)) and 0<=d<360 for d in t['directions']), 'Direção inválida.')
        data = copy.deepcopy(e['data']); data['mission']['photo_targets'] = targets
        return self.commit([dict(id=e['id'],expected_rev=e['rev'],data=data)], 'Ajustar pontos fotográficos', state['project']['revision'])

    def export(self, req):
        state, entities = self.snapshot()
        ids = list(dict.fromkeys(req.get('mission_ids', [])))
        require(ids, 'Selecione missões.')
        selected = [entities.get(i) for i in ids]
        require(all(e and not e['deleted'] and e['data'].get('field_type')=='mission' for e in selected), 'Missão não encontrada.')
        missions = [e['data']['mission'] for e in selected]
        require(len({m['operator']['id'] for m in missions})==1, 'Exporte um pacote por operador.')
        features = [dict(type='Feature', id=e['id'], geometry=e['data']['geometry'], properties={k:e['data'][k] for k in ['type','name','text','number'] if k in e['data']}) for e in entities.values() if not e['deleted'] and e['kind'] in ['feature','label'] and e['data'].get('geometry')]
        files = {'missions.json':encode(missions), 'map.geojson':encode(dict(type='FeatureCollection', features=features))}
        # Existing original raster is portable WGS84; no network tiles needed.
        for layer_id in ['fotomosaico', 'ortofoto']:
            d = entities.get(layer_id, {}).get('data', {})
            h, extent = d.get('media_hash'), d.get('extent')
            if h and extent and d.get('raster_projection','EPSG:4326')=='EPSG:4326' and (self.store.media/h).is_file():
                with self.store.connect() as db: row = db.execute('SELECT mime FROM media WHERE hash=?',(h,)).fetchone()
                suffix = '.jpg' if row and row['mime']=='image/jpeg' else '.png'
                path = 'background/image'+suffix
                files[path] = (self.store.media/h).read_bytes()
                files['background.json'] = encode(dict(file=path, extent=extent, projection='EPSG:4326'))
                break
        raw = pack(state['project']['id'], 'missions', files)
        changes = [dict(id=e['id'], expected_rev=e['rev'], data={**e['data'], 'exported':True, 'exported_at':now()}) for e in selected if not e['data'].get('exported')]
        if changes: self.commit(changes, 'Gerar pacote de missões offline', state['project']['revision'])
        return raw

    def receive_plan(self, raw):
        manifest, results, files = unpack(raw)
        state, entities = self.snapshot()
        require(manifest.get('project_id')==state['project']['id'], 'Este pacote pertence a outro mapa/projeto.')
        require(isinstance(results, dict), 'Resultados inválidos.')
        observations, photos = results.get('observations', []), results.get('photos', [])
        require(isinstance(observations,list) and isinstance(photos,list) and len(observations)+len(photos)<=10000, 'Lista de resultados inválida.')
        changes, media, warnings, seen = [], {}, [], set()
        for typ, items in [('observation', observations), ('field_photo', photos)]:
            for item in items:
                require(isinstance(item,dict), 'Registro inválido.')
                try:validate_profile(item)
                except ValueError as exc:raise FieldError(str(exc)) from exc
                id = item.get('id')
                require(isinstance(id,str) and 0<len(id)<=100 and (typ,id) not in seen, 'Identificador ausente ou repetido.')
                seen.add((typ,id))
                mission_entity = entities.get(item.get('mission_id'))
                require(mission_entity and not mission_entity['deleted'] and mission_entity['data'].get('field_type')=='mission', 'Missão desconhecida.')
                m = mission_entity['data']['mission']; segments = {s['id']:s for s in m['segments']}
                require(item.get('operator_id')==m['operator']['id'], 'O operador não corresponde à missão.')
                require(isinstance(item.get('captured_at'),str) and len(item['captured_at'])<=80, 'Data de coleta ausente.')
                try: datetime.fromisoformat(item['captured_at'].replace('Z','+00:00'))
                except ValueError: raise FieldError('Data de coleta inválida.')
                payload = copy.deepcopy(item)
                if typ=='observation':
                    sid = item.get('segment_id'); s = segments.get(sid)
                    require(s and item.get('segment_rev')==s['rev'], 'Segmento ou revisão não pertence à missão.')
                    answers = item.get('answers')
                    require(isinstance(answers,dict), 'Respostas ausentes.')
                    require(set(answers)<=set(ANSWERS)|{'barriers'}, 'Pergunta desconhecida.')
                    require(answers.get('exists') in ANSWERS['exists'] and answers.get('coverage') in ANSWERS['coverage'], 'Existência e cobertura são obrigatórias.')
                    for key, value in answers.items():
                        if key=='barriers': require(isinstance(value,list) and len(value)<=30 and all(isinstance(v,str) and len(v)<=100 for v in value), 'Barreiras inválidas.')
                        else: require(value in ANSWERS[key], 'Resposta inválida: '+key)
                    if answers['exists'] in ['yes','partial']:
                        require(all(k in answers for k in ['alignment','tactile','accessibility']), 'Verificação incompleta: faltam respostas.')
                        if answers['tactile'] in ['full','partial']: require('tactile_condition' in answers, 'Informe a condição do piso tátil.')
                    payload['baseline'] = s
                    current = entities.get(sid)
                    if not current or current['deleted'] or current['rev']!=s['rev']: warnings.append('Segmento '+s['number']+' alterado ou removido desde a missão.')
                else:
                    require(isinstance(item.get('segment_ids'),list) and item['segment_ids'] and set(item['segment_ids'])<=set(segments), 'Vínculos fotográficos inválidos.')
                    coordinate([item.get('longitude'),item.get('latitude')])
                    direction = item.get('direction_deg')
                    require(direction is None or (isinstance(direction,(int,float)) and not isinstance(direction,bool) and math.isfinite(direction) and 0<=direction<360), 'Direção da foto inválida.')
                    require(item.get('direction_source') in ['sensor','manual','unknown'] and item.get('position_source') in ['gps','manual'], 'Origem da posição/direção inválida.')
                    require(item.get('north_reference') in ['true','magnetic','unknown'], 'Referência de norte ausente.')
                    accuracy = item.get('accuracy_m')
                    require(accuracy is None or (isinstance(accuracy,(int,float)) and math.isfinite(accuracy) and accuracy>=0), 'Precisão inválida.')
                    path = item.get('file',''); require(path.startswith('photos/') and path in files, 'Imagem ausente.')
                    image = files[path]
                    mime = 'image/jpeg' if image.startswith(b'\xff\xd8\xff') else 'image/png' if image.startswith(b'\x89PNG\r\n\x1a\n') else 'image/webp' if image[:4]==b'RIFF' and image[8:12]==b'WEBP' else None
                    require(mime and len(image)<=32*1024**2, 'Imagem inválida ou maior que 32 MB.')
                    if item.get('target_id'): require(item['target_id'] in {t['id'] for t in m['photo_targets']}, 'Alvo fotográfico desconhecido.')
                    h = digest(image); payload['media_hash'] = h; media[h] = (image,path,mime)
                record_id = 'field-'+typ+'-'+id
                data = dict(field_type=typ, payload=payload)
                old = entities.get(record_id)
                if old:
                    require(old['kind']=='source' and old['data']==data, 'Identificador reutilizado com conteúdo diferente. Exporte a edição com um novo ID.')
                    if old['deleted']: changes.append(dict(id=record_id,expected_rev=old['rev'],deleted=False,data=data))
                else: changes.append(self.record(typ, dict(payload=payload), record_id))
        checksum = digest(raw.read_bytes() if isinstance(raw,Path) else raw)
        return dict(revision=state['project']['revision'], checksum=checksum, observations=len(observations), photos=len(photos), new_records=len(changes), duplicate_records=len(observations)+len(photos)-len(changes), warnings=list(dict.fromkeys(warnings)), changes=changes, media=media, manifest=manifest)

    def receive(self, raw, req):
        plan = self.receive_plan(raw)
        require(req.get('checksum')==plan['checksum'] and req.get('expected_revision')==plan['revision'], 'Arquivo ou mapa mudou desde a prévia. Reabra a importação.')
        if not plan['changes']: return dict(ok=True, duplicate=True, new_records=0)
        self.store.backup('Antes de receber resultados de campo')
        for image, name, mime in plan['media'].values(): self.store.save_media(image,name,mime)
        changes = plan['changes'] + [self.record('import', dict(package=plan['manifest'], checksum=plan['checksum'], received_at=now(), observations=plan['observations'], photos=plan['photos']))]
        result = self.commit(changes, 'Receber resultados de campo', plan['revision'])
        return dict(**result, new_records=plan['new_records'])

    def review(self, req):
        state, entities = self.snapshot()
        evidence = entities.get(req.get('evidence_id'))
        require(evidence and not evidence['deleted'] and evidence['data'].get('field_type') in ['observation','field_photo'], 'Evidência não encontrada.')
        require(req.get('expected_revision')==state['project']['revision'], 'O mapa mudou. Reabra a revisão.')
        review_id = 'field-review-'+evidence['id']
        require(review_id not in entities or entities[review_id]['deleted'], 'Esta evidência já foi revisada.')
        action = req.get('action'); require(action in ['accept','keep','defer'], 'Decisão inválida.')
        payload = evidence['data']['payload']; changes = []
        if action=='accept' and evidence['data']['field_type']=='observation':
            e = entities.get(payload['segment_id'])
            require(e and not e['deleted'], 'Segmento removido: concilie sua geometria antes de aplicar.')
            if e['rev']!=payload['segment_rev']: require(req.get('ack_changed') is True, 'O segmento mudou desde a coleta. Confirme a comparação atual.')
            proposed = req.get('attributes', {})
            require(isinstance(proposed,dict) and set(proposed)<={'caminho','piso_tatil','acessivel','estado','observacoes'}, 'Atributo não permitido.')
            for k,v in proposed.items():
                if k in ['caminho','piso_tatil','acessivel']: require(isinstance(v,bool), 'Indicador precisa ser sim ou não.')
                else: require(isinstance(v,str) and len(v)<=10000, 'Texto inválido.')
            data = {**e['data'], **proposed}
            if req.get('validate'):
                a = payload['answers']
                require(a.get('exists')=='yes' and a.get('alignment')=='yes' and a.get('coverage')=='full', 'Verificação parcial ou traçado divergente não pode validar o segmento inteiro.')
                require(a.get('tactile') in ['full','no'] and a.get('accessibility') in ['clear','barriers'], 'Ainda existem condições parciais ou desconhecidas.')
                if a.get('tactile')=='full': require(a.get('tactile_condition') in ['good','damaged','blocked'], 'Condição do piso tátil desconhecida.')
                data.update(status='validado',status_by=req.get('reviewer','Coordenação'),status_at=now())
            changes.append(dict(id=e['id'], expected_rev=e['rev'], data=data))
        elif action=='accept':
            links = [i for i in payload['segment_ids'] if i in entities and not entities[i]['deleted']]
            require(links, 'Segmentos removidos: concilie os vínculos antes de incorporar a foto.')
            photo_id = 'field-image-'+payload['id']
            old_photo = entities.get(photo_id)
            require(not old_photo or old_photo['deleted'], 'Esta foto já está incorporada ao mapa.')
            d = dict(type='photo', geometry=dict(type='Point',coordinates=[payload['longitude'],payload['latitude']]), media_hash=payload['media_hash'],
                     feature_id=links[0], feature_ids=links, captured_at=payload['captured_at'], caption=payload.get('caption',''),
                     direction_deg=payload.get('direction_deg') if payload.get('north_reference')=='true' else None,
                     origin='levantamento de campo', source_metadata=payload)
            changes.append(dict(id=photo_id,kind='photo',layer_id='fotos-campo',expected_rev=old_photo['rev'] if old_photo else 0,data=d))
            for link in links[1:]: changes.append(dict(id=uid(),kind='relation',layer_id=None,expected_rev=0,data={'from':photo_id,'to':link,'type':'field-photo'}))
        if action=='defer': return dict(ok=True, deferred=True)
        prior = entities.get(review_id)
        record = self.record('review', dict(evidence_id=evidence['id'], action=action, at=now(), reviewer=str(req.get('reviewer','Coordenação'))[:100], attributes=req.get('attributes',{}), note=str(req.get('note',''))[:4000]), review_id)
        if prior: record['expected_rev'] = prior['rev']
        changes.append(record)
        self.store.backup('Antes de incorporar levantamento de campo')
        return self.commit(changes, 'Revisar resultado de campo', state['project']['revision'], ack_validated=True)
