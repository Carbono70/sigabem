"""Explainable audio-location suggestions, never confirmed map or locality edits."""
import re
import unicodedata

def norm(value):
    text = ''.join(c for c in unicodedata.normalize('NFD', str(value).lower()) if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9]+', ' ', text)).strip()

def mentions(name, text):
    name = norm(name)
    return len(name) >= 2 and re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', norm(text)) is not None

def expanded(text):
    text = norm(text)
    extra = []
    for match in re.finditer(r'\bblocos?\s+([a-z])\b(?:\s+(?:e|ao|a)\s+(?:o\s+)?(?:bloco\s+)?([a-z])\b)?', text):
        extra.extend('bloco '+letter for letter in match.groups() if letter)
    return text + ' ' + ' '.join(extra)

def audio_suggestions(data, state, options):
    transcript = data.get('transcript', '').strip()
    if not transcript: return []
    live = {e['id']: e for e in state['entities'] if not e['deleted']}
    details = data.get('transcription', {})
    segments = details.get('segments', []) if details.get('transcript') == transcript else []
    result = {}; direct_representations = set()
    def add(field, id, evidence, quote='', confidence='medium', start=None):
        choice = next((o for o in options[field] if o['id']==id), None)
        if not choice or (field, id) in result: return
        result[field, id] = {**choice, 'field': field, 'evidence': evidence, 'quote': quote[:600], 'confidence': confidence, 'start_s': start, 'review_status': 'pending'}
    def excerpt(alias):
        for s in segments:
            if mentions(alias, expanded(s['text'])): return s['text'], s.get('start')
        return transcript[:600], None
    text = expanded(transcript)
    for field, choices in options.items():
        for choice in choices:
            e = live[choice['id']]; d = e['data']
            aliases = [choice['name']]
            if field == 'locality_ids':
                aliases += [d.get('short_name') or '', d.get('full_name') or '']
                aliases += d.get('aliases', []) if isinstance(d.get('aliases'), list) else []
            for alias in aliases:
                if not mentions(alias, text): continue
                quote, start = excerpt(alias)
                add(field, e['id'], 'menção no áudio; confirmar local de filmagem', quote, 'high', start)
                if field == 'locality_ids': direct_representations.update(d.get('representation_ids', []))
                break
    # Areas representing explicitly named localities are related as context.
    for id in direct_representations:
        add('area_ids', id, 'representação da localidade mencionada no áudio', confidence='medium')
    # A partition requires both named reference buildings, not just one common landmark.
    for choice in options['partition_ids']:
        e = live[choice['id']]; d = e['data']; refs = set(d.get('reference_ids', []))
        if d.get('region_kind') == 'between' and len(refs) >= 2 and refs.issubset(direct_representations):
            add('partition_ids', e['id'], 'partição entre referências citadas no áudio; confirmar percurso', transcript[:600], 'medium')
    # Route numbers spoken as 260 or 2-2-5 are resolved against actual current route IDs.
    numbers = set()
    for m in re.finditer(r'\b(?:trecho|segmento)\s+(\d{1,4}(?:\s*[- ]\s*\d){0,3})\b', transcript.lower()):
        value = re.sub(r'\D', '', m.group(1))
        if value: numbers.add(int(value))
    routes = [e for e in live.values() if e['kind']=='feature' and e['data'].get('type')=='route' and e['data'].get('number_namespace','route')=='route' and e['data'].get('number') in numbers]
    if not routes: return list(result.values())
    try:
        from shapely.geometry import shape
        from shapely.ops import transform
        from pyproj import Transformer
        project = Transformer.from_crs('EPSG:4326','EPSG:31983',always_xy=True).transform
        for route in routes:
            rd = route['data']; line = transform(project, shape(rd['geometry'])); number = rd['number']
            note = rd.get('observacoes', '')
            nearby_representations = set()
            for field in ('area_ids', 'partition_ids'):
                for choice in options[field]:
                    d = live[choice['id']]['data']; g = d.get('geometry', {})
                    if g.get('type') not in ('Polygon', 'MultiPolygon'): continue
                    polygon = transform(project, shape(g))
                    if field == 'partition_ids':
                        if line.length and line.intersection(polygon).length / line.length > .05:
                            add(field, choice['id'], f'partição atravessada pelo segmento {number} citado no áudio', confidence='medium')
                    elif line.distance(polygon) <= 12:
                        nearby_representations.add(choice['id'])
                        add(field, choice['id'], f'área a até 12 m do segmento {number} citado no áudio', confidence='low')
            for choice in options['locality_ids']:
                d = live[choice['id']]['data']
                if mentions(choice['name'], note):
                    add('locality_ids', choice['id'], f'contexto cadastrado do segmento {number} citado no áudio', note, 'medium')
                elif set(d.get('representation_ids', [])) & nearby_representations:
                    add('locality_ids', choice['id'], f'localidade próxima do segmento {number} citado no áudio', confidence='low')
    except ImportError:
        pass
    return list(result.values())
