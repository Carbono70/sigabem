"""Local media catalogue. Map membership remains authoritative in photo entities."""
import copy
import hashlib
import json
import math
import mimetypes
import os
from pathlib import Path
import shutil
import subprocess
import unicodedata
import uuid

PHOTO = {'.jpg', '.jpeg', '.png', '.webp', '.tif', '.tiff', '.heic'}
VIDEO = {'.mp4', '.mov', '.m4v', '.webm', '.avi', '.mkv'}

def cover_images(records, media_root):
    return [{'source_id':e['id'],'source_revision':e['rev'],'media_hash':e['data']['media_hash'],
             'name':e['data'].get('name',''),'caption':e['data'].get('caption',''),'credit':e['data'].get('credit'),'license':e['data'].get('license'),
             'category':'capas','available':(media_root/e['data']['media_hash']).is_file(),
             'media_url':'/media/'+e['data']['media_hash']}
            for e in records if not e.get('deleted') and e['data'].get('type')=='media_repository'
            and e['data'].get('kind')=='photo' and 'capas' in e['data'].get('categories',[])]

def normalized(s):
    return ''.join(c for c in unicodedata.normalize('NFD', str(s).lower()) if not unicodedata.combining(c))

class Repository:
    def __init__(self, store):
        self.store = store
        self.root = store.root.parent / 'repositorio-midias'
        for name in ('fotos/entrada', 'fotos/mapa', 'fotos/capas', 'videos/entrada', 'modelos'):
            (self.root / name).mkdir(parents=True, exist_ok=True)

    def options(self, state):
        result = {'locality_ids': [], 'area_ids': [], 'partition_ids': []}
        for e in state['entities']:
            if e['deleted']: continue
            d = e['data']; kind = None
            if d.get('type') == 'locality_record': kind = 'locality_ids'
            elif e['layer_id'] == 'particionamento' and e['kind'] == 'feature': kind = 'partition_ids'
            elif e['kind'] == 'feature' and d.get('geometry', {}).get('type') in ('Polygon', 'MultiPolygon'): kind = 'area_ids'
            if kind: result[kind].append({'id': e['id'], 'name': d.get('name') or e['id']})
        return result

    def list(self):
        state = self.store.state(True)
        photos = {}
        for e in state['entities']:
            if e['kind'] == 'photo' and not e['deleted']:
                photos.setdefault(e['data'].get('media_hash'), []).append(e)
        items = []
        for e in state['entities']:
            if e['deleted'] or e['data'].get('type') != 'media_repository': continue
            linked = photos.get(e['data']['media_hash'], [])
            public=copy.deepcopy(e)
            for detection in public['data'].get('visual',{}).get('detections',[]):detection.pop('embedding',None)
            items.append({**public, 'map': bool(linked), 'photo_ids': [p['id'] for p in linked]})
        return {'items': items, 'options': self.options(state), 'categories':[{'id':'capas','name':'Capas'}], 'directories': {k: str(self.root / k) for k in ('fotos/entrada', 'fotos/mapa', 'fotos/capas', 'videos/entrada')}, 'revision': state['project']['revision']}

    def covers(self):
        state=self.store.state()
        return {'contract_version':'sigabem.cover-images/1','project_id':state['project']['id'],
                'project_revision':state['project']['revision'],'directory':str(self.root/'fotos/capas'),
                'category':{'id':'capas','name':'Capas'},'items':cover_images(state['entities'],self.store.media)}

    def change(self, changes, description):
        if changes: self.store.operate({'id': str(uuid.uuid4()), 'session': 'repositorio', 'actor': 'Gestão de mídias', 'description': description, 'changes': changes})

    def scan(self, covers_only=False, expected_project_id=None, problem_class=None):
        from server import now
        with self.store.lock:
            state = self.store.state(True)
            if expected_project_id is not None and state['project']['id']!=expected_project_id:
                if problem_class is None:
                    from server import Problem
                    problem_class=Problem
                raise problem_class('O acervo pertence a outro mapa. Atualize a fonte antes de buscar capas.',409)
            known = {e['data']['media_hash']: e for e in state['entities'] if e['data'].get('type') == 'media_repository' and not e['deleted']}
            entries = {}; errors = []; cover_hashes=set()
            # Existing map photos are imported without changing any map record.
            for e in ([] if covers_only else state['entities']):
                if e['kind'] != 'photo' or e['deleted'] or not e['data'].get('media_hash'): continue
                d = e['data']; h = d['media_hash']
                with self.store.connect() as db: row = db.execute('SELECT name FROM media WHERE hash=?', (h,)).fetchone()
                entries.setdefault(h, {'name': row['name'] if row else h, 'kind': 'photo', 'geometry': d.get('geometry'), 'direction_deg': d.get('direction_deg'), 'direction_source': d.get('direction_source'), 'caption': d.get('caption', ''), 'feature_id': d.get('feature_id'), 'origin': 'Foto já existente no mapa'})
            roots = [self.root/'fotos/capas'] if covers_only else [self.root / 'fotos', self.root / 'videos', self.store.root.parent / 'vistoria' / 'uploads']
            for root in roots:
                if not root.exists(): continue
                for p in root.rglob('*'):
                    if not p.is_file() or p.is_symlink() or p.suffix.lower() not in (PHOTO if covers_only else PHOTO | VIDEO): continue
                    try:
                        digest = hashlib.sha256()
                        with p.open('rb') as f:
                            for b in iter(lambda: f.read(1024*1024), b''): digest.update(b)
                        h = digest.hexdigest()
                        if p.is_relative_to(self.root/'fotos/capas') and p.suffix.lower() in PHOTO:cover_hashes.add(h)
                        if h in known or h in entries: continue
                        target = self.store.media / h
                        if not target.exists():
                            tmp = target.with_name(h + '.' + str(uuid.uuid4()) + '.tmp')
                            shutil.copyfile(p, tmp)
                            check = hashlib.sha256()
                            with tmp.open('rb') as f:
                                for b in iter(lambda: f.read(1024*1024), b''): check.update(b)
                            if check.hexdigest() != h:
                                tmp.unlink(); raise ValueError('Arquivo mudou durante a leitura')
                            os.replace(tmp, target)
                        with self.store.connect() as db: db.execute('INSERT OR IGNORE INTO media VALUES(?,?,?,?,?)', (h, p.name, mimetypes.guess_type(p.name)[0] or 'application/octet-stream', p.stat().st_size, now()))
                        d = {'name': p.name, 'kind': 'photo' if p.suffix.lower() in PHOTO else 'video', 'origin': str(p), 'transcript': ''}
                        metadata = p.with_suffix(p.suffix + '.json')
                        if metadata.exists():
                            try:
                                info = json.loads(metadata.read_text(encoding='utf-8-sig'))
                                d['name'] = str(info.get('name') or p.name)
                                d['transcript'] = str(info.get('transcript') or info.get('transcription') or '')[:200000]
                            except (ValueError, OSError, AttributeError): pass
                        sidecar = p.with_suffix(p.suffix + '.txt')
                        if sidecar.exists(): d['transcript'] = sidecar.read_text(encoding='utf-8-sig')[:200000]
                        if d['kind'] == 'photo':
                            try:
                                from PIL import Image
                                try:
                                    import pillow_heif
                                    pillow_heif.register_heif_opener()
                                except ImportError:pass
                                with Image.open(p) as im:
                                    gps = im.getexif().get_ifd(34853)
                                    def degrees(v): return float(v[0])+float(v[1])/60+float(v[2])/3600
                                    if 2 in gps and 4 in gps:
                                        lat = degrees(gps[2])*(-1 if gps.get(1)=='S' else 1); lon = degrees(gps[4])*(-1 if gps.get(3)=='W' else 1)
                                        d['geometry'] = {'type': 'Point', 'coordinates': [lon, lat]}
                                    if 17 in gps: d['direction_deg'] = float(gps[17]) % 360
                                    d['direction_reference'] = gps.get(16, '')
                            except (ImportError, OSError, ValueError, TypeError, KeyError): pass
                        entries[h] = d
                    except Exception as ex: errors.append({'file': str(p), 'error': str(ex)})
            changes = []
            for h, d in entries.items():
                if h in known: continue
                d.update(type='media_repository', media_hash=h, locality_ids=[], area_ids=[], partition_ids=[], review_status='pending',categories=['capas'] if h in cover_hashes else [])
                self.suggest(d, state)
                changes.append({'id': 'media-repository/' + h, 'kind': 'source', 'layer_id': None, 'expected_rev': 0, 'data': d})
            imported = len(changes)
            for e in known.values():
                d = copy.deepcopy(e['data'])
                if covers_only and d['media_hash'] not in cover_hashes:continue
                if d['media_hash'] in cover_hashes:d['categories']=list(dict.fromkeys([*d.get('categories',[]),'capas']))
                if not covers_only:self.suggest(d, state)
                if d != e['data']: changes.append({**e, 'expected_rev': e['rev'], 'data': d})
            self.change(changes, 'Catalogar mídias; preservar fotos do mapa')
            return {**self.list(), 'imported': imported, 'errors': errors}

    def suggest(self, d, state):
        text = normalized(d.get('transcript', '') + ' ' + d.get('name', '') + ' ' + d.get('caption', ''))
        suggestions = []
        options = self.options(state)
        if d.get('kind') == 'video' and d.get('transcript'):
            from media_classification import audio_suggestions
            suggestions.extend(audio_suggestions(d, state, options))
        for kind, choices in options.items():
            for choice in choices:
                name = normalized(choice['name'])
                if len(name) >= 4 and name in text and not (d.get('kind') == 'video' and d.get('transcript')): suggestions.append({**choice, 'field': kind, 'evidence': 'descrição ou nome do arquivo'})
        if d.get('geometry'):
            try:
                from shapely.geometry import shape
                point = shape(d['geometry'])
                for e in state['entities']:
                    if e['deleted'] or e['kind'] != 'feature': continue
                    geom = e['data'].get('geometry', {})
                    if geom.get('type') in ('Polygon', 'MultiPolygon') and shape(geom).covers(point):
                        suggestions.append({'id': e['id'], 'name': e['data'].get('name', e['id']), 'field': 'partition_ids' if e['layer_id']=='particionamento' else 'area_ids', 'evidence': 'posição GPS dentro do polígono'})
            except ImportError: pass
        d['suggestions'] = suggestions

    def save(self, req):
        from server import Problem
        with self.store.lock:
            state = self.store.state(True); entities = {e['id']: e for e in state['entities']}
            old = entities.get(req.get('id'))
            if not old or old['data'].get('type') != 'media_repository': raise Problem('Mídia inexistente.', 404)
            if req.get('expected_rev') != old['rev']: raise Problem('Registro alterado. Recarregue antes de salvar.', 409)
            d = copy.deepcopy(old['data']); patch = req.get('data', {})
            for key in ('name', 'caption', 'transcript', 'review_status', 'geometry', 'direction_deg', 'locality_ids', 'area_ids', 'partition_ids','categories'):
                if key in patch: d[key] = patch[key]
            for key in ('name', 'caption', 'transcript', 'review_status'):
                if key in d and not isinstance(d[key], str): raise Problem('Texto inválido: ' + key)
            if d.get('review_status') not in ('pending', 'confirmed'): raise Problem('Revisão inválida.')
            if not isinstance(d.get('categories',[]),list) or any(x!='capas' for x in d.get('categories',[])):raise Problem('Categoria inválida.')
            if 'capas' in d.get('categories',[]) and d.get('kind')!='photo':raise Problem('Capas devem ser fotos.')
            for key, choices in self.options(state).items():
                if not isinstance(d[key], list) or any(x not in {c['id'] for c in choices} for x in d[key]): raise Problem('Vínculo inválido: ' + key)
            angle = d.get('direction_deg')
            if angle != old['data'].get('direction_deg'):
                d['direction_source'] = 'repository_review' if angle is not None else None
            if angle is not None and (isinstance(angle, bool) or not isinstance(angle, (int, float)) or not math.isfinite(angle) or not 0 <= angle < 360): raise Problem('Azimute deve estar entre 0 e 360 graus.')
            if d.get('geometry'):
                from server import geometry_check
                geometry_check(d['geometry'])
                if d['geometry']['type'] != 'Point': raise Problem('Informe uma posição pontual.')
            self.suggest(d, state)
            changes = []
            linked = [e for e in entities.values() if not e['deleted'] and e['kind']=='photo' and e['data'].get('media_hash')==d['media_hash']]
            if linked: d['map_photo_ids'] = [e['id'] for e in linked]
            if 'map' in req and not isinstance(req['map'], bool): raise Problem('Mapa deve ser sim ou não.')
            desired = req.get('map', bool(linked))
            if desired and d['kind'] != 'photo': raise Problem('Somente fotos podem ser inseridas no mapa.')
            if desired and not linked and (not d.get('geometry') or d.get('direction_deg') is None): raise Problem('Para inserir no mapa, informe latitude, longitude e azimute.')
            if not desired:
                changes.extend({**e, 'expected_rev': e['rev'], 'deleted': True} for e in linked)
            elif linked:
                for e in linked:
                    pd = copy.deepcopy(e['data'])
                    for key in ('geometry', 'direction_deg', 'caption', 'locality_ids', 'area_ids', 'partition_ids'):
                        if d.get(key) != old['data'].get(key): pd[key] = d.get(key)
                    if pd.get('direction_deg') != e['data'].get('direction_deg'): pd['direction_source'] = d.get('direction_source')
                    if pd != e['data']: changes.append({**e, 'expected_rev': e['rev'], 'data': pd})
            else:
                previous_ids = d.get('map_photo_ids') or ['repository-photo/' + d['media_hash']]
                for pid in previous_ids:
                    previous = entities.get(pid)
                    pd = copy.deepcopy(previous['data']) if previous else {'geometry': d['geometry'], 'direction_deg': d['direction_deg'], 'media_hash': d['media_hash'], 'caption': d.get('caption', ''), 'locality_ids': d['locality_ids'], 'area_ids': d['area_ids'], 'partition_ids': d['partition_ids']}
                    for key in ('geometry', 'direction_deg', 'caption', 'locality_ids', 'area_ids', 'partition_ids'):
                        if d.get(key) != old['data'].get(key): pd[key] = d.get(key)
                    changes.append({'id': pid, 'kind': 'photo', 'layer_id': previous['layer_id'] if previous else 'fotos-campo', 'expected_rev': previous['rev'] if previous else 0, 'data': pd})
            changes.append({**old, 'expected_rev': old['rev'], 'data': d})
            self.change(changes, 'Editar mídia e participação no mapa')
            return self.list()

    def transcribe(self, req):
        from server import Problem
        item = next((e for e in self.list()['items'] if e['id']==req.get('id')), None)
        if not item or item['data']['kind'] != 'video': raise Problem('Selecione um vídeo.')
        if req.get('expected_rev') != item['rev']: raise Problem('Registro alterado. Recarregue antes de transcrever.', 409)
        # Offline only: user supplies a local faster-whisper model; no implicit downloads.
        model = self.root / 'modelos' / 'whisper'
        if not (model / 'model.bin').exists(): raise Problem('Modelo local ausente. Copie um modelo faster-whisper para ' + str(model) + ', ou preencha a transcrição ao ouvir o vídeo.')
        runtime = Path(__file__).resolve().parents[2] / 'runtime/envs/transcricao/Scripts/python.exe'
        if not runtime.is_file(): raise Problem('O ambiente local de transcrição não está instalado.')
        process = subprocess.run([str(runtime), '-B', str(Path(__file__).with_name('transcription_worker.py')), '--model', str(model), '--file', str(self.store.media / item['data']['media_hash'])], capture_output=True, text=True, encoding='utf-8', timeout=3600, creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        if process.returncode: raise Problem('Falha na transcrição local: ' + process.stderr[-1500:])
        return self.apply_transcription(req, json.loads(process.stdout))

    def apply_transcription(self, req, result):
        from server import Problem
        with self.store.lock:
            state = self.store.state(True)
            item = next((e for e in state['entities'] if e['id']==req.get('id') and not e['deleted']), None)
            if not item or item['data'].get('type')!='media_repository' or item['data'].get('kind')!='video': raise Problem('Vídeo inexistente.')
            if item['rev'] != req.get('expected_rev'): raise Problem('Vídeo alterado durante a transcrição. Recarregue antes de tentar novamente.', 409)
            d = copy.deepcopy(item['data']); d.update(transcript=result.get('transcript', ''), transcription=result, review_status='pending')
            if result.get('geometry') and not d.get('geometry'):
                d.update(geometry=result['geometry'],location_source=result.get('location_source','video_metadata'))
            self.suggest(d, state)
            self.change([{**item, 'expected_rev': item['rev'], 'data': d}], 'Transcrição local e sugestões de contexto do vídeo')
            return self.list()
