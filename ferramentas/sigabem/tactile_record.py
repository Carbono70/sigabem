"""Additive, historical tactile evidence contract. Never applies operational values."""
import math

TYPE = 'tactile_segment_record'
SCHEMA = 'gragoata.tactile-segment/1'
SOURCES = {'field', 'map', 'automatic', 'reported', 'unknown'}


def validate(d, fail):
    def need(ok, message):
        if not ok: raise fail('Ficha tátil: '+message)
    def number(v):
        return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)
    def text(v): return isinstance(v, str) and bool(v.strip())
    def measure(v):
        need(isinstance(v, dict), 'valor deve conter fonte e referência.')
        need(v.get('source') in SOURCES, 'fonte inválida.')
        need(text(v.get('reference')), 'referência ausente.')
        need('value' in v and 'uncertainty' in v, 'valor/incerteza devem ser explícitos (null se desconhecidos).')
        need(v['uncertainty'] is None or (number(v['uncertainty']) and v['uncertainty'] >= 0), 'incerteza inválida.')
        if isinstance(v['value'], float): need(math.isfinite(v['value']), 'valor não finito.')
    def positive(v, unit, integer=False):
        measure(v); value=v['value']
        need(v.get('unit') == unit, 'unidade esperada: '+unit)
        need(value is None or (number(value) and value >= 0 and (not integer or int(value)==value)), 'medida/contagem inválida.')
    need(d.get('schema') == SCHEMA, 'versão de contrato não suportada.')
    need('geometry' not in d, 'geometria exige proposta separada.')
    need(text(d.get('segment_id')), 'segmento ausente.')
    for key in ['record_version', 'base_segment_revision', 'base_project_revision']:
        need(type(d.get(key)) is int and d[key] >= (1 if key=='record_version' else 0), key+' inválido.')
    for key in ['created_at', 'author', 'project_id']:
        need(text(d.get(key)), key+' ausente.')
    need(d.get('previous_record_id') is None or text(d['previous_record_id']), 'versão anterior inválida.')
    evidence=d.get('evidence'); need(isinstance(evidence,list), 'evidências devem ser uma lista.')
    ids=[]
    for e in evidence:
        need(isinstance(e,dict) and text(e.get('id')) and text(e.get('reference')), 'evidência sem identificação/referência.')
        ids.append(e['id'])
    need(len(ids)==len(set(ids)), 'evidências duplicadas.')
    observed=d.get('observed'); adopted=d.get('adopted')
    need(isinstance(observed,dict) and isinstance(adopted,dict), 'observed/adopted devem ser objetos separados.')
    for field,v in adopted.items():
        measure(v)
        review=v.get('review',{})
        need(text(review.get('reviewer')) and text(review.get('reviewed_at')) and review.get('decision')=='adopted', 'valor adotado requer revisão humana explícita.')
        need(isinstance(v.get('evidence_ids'),list) and bool(v['evidence_ids']) and set(v['evidence_ids'])<=set(ids), 'valor adotado sem evidência rastreável.')
        need(field not in {'geometry','nodeA','nodeB','crosswalk_id','crosswalk_endpoint'}, 'geometria/topologia devem ser propostas separadas.')
    lengths=d.get('lengths'); need(isinstance(lengths,dict) and set(lengths)=={'map','field','automatic'}, 'comprimentos mapa/campo/automático devem estar separados.')
    for key,v in lengths.items():
        positive(v,'m'); need(v['source']==key or (v['value'] is None and v['source']=='unknown'), 'fonte incompatível com comprimento '+key)
    for field in ['color_reported','color_estimated','environment','conditions']:
        if field in observed: measure(observed[field])
    for field,v in observed.get('counts_by_type',{}).items():positive(v,'count',True)
    if 'environment' in observed:
        need(observed['environment']['value'] in [None,'outdoor','covered_passage','pilotis','indoor','pending'], 'classificação de entorno inválida.')
        need(observed['environment'].get('method') != 'building_intersection', 'interseção com edifício não comprova cobertura.')
    spans=observed.get('spans',[]); need(isinstance(spans,list), 'trechos devem ser lista.')
    for span in spans:
        need(isinstance(span,dict) and number(span.get('from_a_m')) and number(span.get('to_a_m')) and 0<=span['from_a_m']<=span['to_a_m'], 'intervalo deve ser medido desde A.')
        need(text(span.get('distance_reference')), 'referência de distância do trecho ausente.')
        for field,v in span.get('dimensions',{}).items(): positive(v,'m')
        for field,v in span.get('counts_by_type',{}).items(): positive(v,'count',True)
        if 'environment' in span:
            measure(span['environment'])
            need(span['environment']['value'] in [None,'outdoor','covered_passage','pilotis','indoor','pending'], 'entorno do trecho inválido.')
            need(span['environment'].get('method')!='building_intersection', 'interseção não comprova cobertura do trecho.')
    for event in observed.get('occurrences',[]):
        need(isinstance(event,dict) and number(event.get('from_a_m')) and event['from_a_m']>=0 and text(event.get('distance_reference')), 'ocorrência sem distância desde A e referência.')
        measure(event.get('observation'))
    endpoints=d.get('endpoints'); need(isinstance(endpoints,dict) and set(endpoints)=={'A','B'}, 'extremos A/B obrigatórios.')
    for endpoint in endpoints.values():
        need(isinstance(endpoint,dict), 'extremo inválido.')
        need(endpoint.get('node_id') is None or text(endpoint['node_id']), 'nó histórico inválido.')
        for key in ['curb_marker_ids','alert_set_ids']:
            need(isinstance(endpoint.get(key),list) and all(text(x) for x in endpoint[key]), key+' deve conter IDs.')
        need('angle_deg' not in endpoint, 'ângulo pertence a um par de arestas, não a um extremo.')
        for field in ['description','measurement_landmark','alert_arrangement']:
            if field in endpoint:measure(endpoint[field])
    alert_ids=[]
    for group in d.get('alert_sets',[]):
        need(isinstance(group,dict) and text(group.get('id')), 'conjunto de alerta sem ID estável.')
        alert_ids.append(group['id'])
        need(isinstance(group.get('member_edges'),list) and len(group['member_edges'])>=1, 'conjunto sem arestas.')
        for edge in group['member_edges']: edge_ref(edge,need)
        measure(group.get('installed'))
        need(group['installed']['value'] is None or type(group['installed']['value']) is bool, 'instalação deve ser sim/não/desconhecido.')
    need(len(alert_ids)==len(set(alert_ids)), 'conjuntos duplicados.')
    for endpoint in endpoints.values(): need(set(endpoint['alert_set_ids'])<=set(alert_ids), 'conjunto de alerta não descrito.')
    for angle in d.get('junction_angles',[]):
        need(isinstance(angle,dict) and text(angle.get('node_id')), 'ângulo sem nó.')
        edge_ref(angle.get('incoming'),need);edge_ref(angle.get('outgoing'),need)
        need(angle['incoming']!=angle['outgoing'], 'par de arestas deve ser distinto.')
        need(angle['incoming']['endpoint']==('B' if angle['incoming']['direction']=='A_to_B' else 'A'), 'sentido de chegada incompatível com extremo.')
        need(angle['outgoing']['endpoint']==('A' if angle['outgoing']['direction']=='A_to_B' else 'B'), 'sentido de saída incompatível com extremo.')
        need(angle.get('convention')=='signed_turn_degrees', 'convenção angular inválida.')
        measurements=angle.get('measurements')
        need(isinstance(measurements,dict) and set(measurements)=={'map','field','automatic'}, 'ângulos de mapa/campo/automático devem estar separados.')
        for key,measurement in measurements.items():
            measure(measurement);v=measurement['value']
            need(measurement['source']==key or (v is None and measurement['source']=='unknown'), 'fonte do ângulo incompatível.')
            need(measurement.get('unit')=='deg' and (v is None or (number(v) and -180<=v<=180)), 'ângulo inválido.')


def edge_ref(edge,need):
    need(isinstance(edge,dict) and isinstance(edge.get('segment_id'),str) and bool(edge['segment_id']) and edge.get('endpoint') in ['A','B'] and edge.get('direction') in ['A_to_B','B_to_A'], 'aresta deve identificar segmento, extremo e sentido.')


def validate_change(before, after, current, project, fail):
    """Called only for a new transaction, not for undo/restore or old records."""
    if after['deleted']:return
    if before and before['data'].get('type')==TYPE and before['data']!=after['data']:
        raise fail('Ficha tátil imutável: crie uma nova versão.')
    if after['data'].get('type')!=TYPE:return
    d=after['data'];validate(d,fail)
    if before:
        if before['deleted']:raise fail('Ficha desfeita: crie nova revisão ou restaure pelo mecanismo de histórico.')
        if before['data']!=d: raise fail('Ficha tátil imutável: crie uma nova versão.')
        return
    if d['project_id']!=project['id'] or d['base_project_revision']!=project['revision']:
        raise fail('Ficha tátil: revisão-base do projeto mudou; refaça a prévia.')
    route=current.get(d['segment_id'])
    if not route or route['deleted'] or route['data'].get('type')!='route' or route['rev']!=d['base_segment_revision']:
        raise fail('Ficha tátil: segmento mudou ou foi removido/dividido; reconcilie a ficha.')
    previous=current.get(d.get('previous_record_id'))
    if d['record_version']==1:
        if previous or d.get('previous_record_id'):raise fail('Primeira ficha não pode indicar versão anterior.')
    elif not previous or previous['data'].get('type')!=TYPE or previous['data'].get('segment_id')!=d['segment_id'] or previous['data'].get('record_version')!=d['record_version']-1:
        raise fail('Ficha tátil: cadeia de versões inválida.')
    versions=[e for e in current.values() if not e['deleted'] and e['data'].get('type')==TYPE and e['data'].get('segment_id')==d['segment_id']]
    if any(e['data']['record_version']>=d['record_version'] for e in versions):raise fail('Já existe esta versão ou versão mais recente da ficha.')
