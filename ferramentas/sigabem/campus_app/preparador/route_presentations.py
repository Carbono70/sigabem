"""Map-derived presentation proposals. Never changes legacy scripts or approves facts/audio."""
import copy,hashlib,json
import navigation_texts as nt
from route_presentation_rules import estimated_distance, VERSION

def propose(project,route_id,purposes=None):
    route=next(r for r in project['routes'] if r['id']==route_id);snapshot=project['source']['snapshot']
    segments={s['id']:s for s in snapshot['segments']};pois={p['id']:p for p in snapshot['pois']}
    places={p['id']:p for p in (project.get('locality_configuration') or {}).get('localities',[])}
    def name(end):return places.get(route.get(end+'_locality_id'),{}).get('name') or pois[route[end]]['name']
    origin,destination=name('origin'),name('destination');edges=[segments[s] for s in route['segment_ids']]
    distance=sum(item['length_m'] for item in route['path']);metres=estimated_distance(distance)
    warnings=[]
    if any(s.get('escada') is True for s in edges):warnings.append('O percurso inclui escada cadastrada.')
    if any(s.get('acessivel') is False for s in edges):warnings.append('Há trecho cadastrado como não acessível.')
    if any(s.get('rampa') is True for s in edges):warnings.append('Há rampa cadastrada no percurso.')
    if any(s.get('faixa_pedestre') is True for s in edges):warnings.append('Há travessia cadastrada por faixa de pedestres.')
    elif any(s.get('rua') is True for s in edges):warnings.append('O percurso inclui trecho cadastrado como rua; confira as condições de circulação.')
    if all(s.get('piso_tatil') is True and s.get('tatil_interrupcoes') is not True for s in edges):tactile='O caminho consta como sinalizado com piso tátil ao longo do percurso.'
    elif any(s.get('piso_tatil') is False for s in edges):tactile='Há trecho cadastrado sem piso tátil; a sinalização tátil não cobre todo o percurso.'
    else:tactile='A continuidade da sinalização tátil não está confirmada em todo o percurso.'
    summary=f'De {origin} até {destination}, em {metres}, estimados pelo mapa. '+' '.join(warnings)
    overview=summary.strip()+' '+tactile+' Vou apresentar as orientações por trechos. Você também poderá consultar segmento a segmento. Confirme a chegada quando alcançar a referência indicada; ouvir uma instrução não confirma o deslocamento.'
    import preparation_rules
    overview=preparation_rules.append(project,route,'overview',overview)
    proposals={'alternative_summary':summary.strip(),'journey_overview':overview,'departure_preparation':f'A partida prevista é no acesso {pois[route["origin"]]["name"]}. Confirme sua posição antes de iniciar. A orientação física de saída deve ser conferida.','arrival_guidance':f'A chegada prevista é no acesso {pois[route["destination"]]["name"]}, que atende a {destination}. Confirme a chegada apenas quando identificar o acesso. Isso não comprova orientação interna até salas.'}
    arrival=(pois[route['destination']].get('source_metadata') or {}).get('arrival_description')
    destination_poi=pois[route['destination']]
    arrival_sources=[e for e in project.get('navigation_texts',nt.empty())['entries'] if e['target_type']=='access' and e['purpose']=='arrival_guidance' and e['target_id'] in (destination_poi['id'],destination_poi.get('source_id'))]
    arrival_source=arrival_sources[0] if len(arrival_sources)==1 else None
    if not (isinstance(arrival,str) and arrival.strip()) and arrival_source:arrival=arrival_source['text']
    if isinstance(arrival,str) and arrival.strip():proposals['arrival_guidance']=arrival.strip()
    value=copy.deepcopy(project.get('navigation_texts',nt.empty()));existing={(b['route_id'],b['purpose']) for b in value['bindings']};known={e['id'] for e in value['entries']};added=[];skipped=[]
    for purpose,text in proposals.items():
        if purposes is not None and purpose not in purposes:continue
        if (route_id,purpose) in existing:skipped.append(purpose);continue
        key=hashlib.sha256(json.dumps([project['source']['sha256'],route_id,purpose,text],ensure_ascii=False).encode()).hexdigest()[:24]
        e=nt.draft('route-proposal:'+key,'route',route_id,purpose,text,evidence=[{'method':'registered_route_geometry_and_attributes','source_sha256':project['source']['sha256']}],notes=['Sugestão automática para revisão factual/editorial. Distância estimada pela geometria; condições físicas não certificadas.'],source_refs=[{'map_revision':snapshot['revision'],'route_id':route_id,'segment_ids':route['segment_ids'],'directions':[x['forward'] for x in route['path']]}])
        e['generator']=VERSION
        if purpose=='journey_overview':e['include_section_count']=True
        if purpose=='arrival_guidance' and isinstance(arrival,str) and arrival.strip():
            target=pois[route['destination']].get('source_id',route['destination'])
            base=next((x for x in snapshot.get('locality_context',{}).get('records',[]) if x['id']==target),None)
            if base:e['source_refs'].append({'target_id':target,'target_revision':base['rev'],'map_revision':snapshot['revision']})
            if arrival_source:
                e['source_refs'].extend(copy.deepcopy(arrival_source['source_refs']))
                e['source_refs'].append({'id':arrival_source['id'],'revision':arrival_source['revision'],'text_hash':arrival_source['text_hash'],'map_revision':snapshot['revision']})
            e['review_notes'].append('Texto de chegada proveniente do campo arrival_description do próprio acesso; ainda exige revisão no contexto do trajeto.')
        if e['id'] not in known:value['entries'].append(e);known.add(e['id'])
        value['bindings'].append({'route_id':route_id,'purpose':purpose,'text_id':e['id']});added.append(e['id'])
    nt.validate(value,project);project['navigation_texts']=value
    suggestions=[]
    for e in value['entries']:
        if e['target_type']!='access':continue
        destination_poi=pois[route['destination']]
        if e['purpose']=='arrival_guidance' and e['target_id'] in (destination_poi['id'],destination_poi.get('source_id')):suggestions.append({'purpose':'arrival_guidance','text_id':e['id'],'review_status':e['review_status']})
        for end,purpose in [('origin','departure_preparation'),('destination','destination_entry')]:
            poi=pois[route[end]]
            if e['target_id'] in (poi['id'],poi.get('source_id')) and e['purpose']==('exit_guidance' if end=='origin' else 'entry_guidance'):suggestions.append({'purpose':purpose,'text_id':e['id'],'review_status':e['review_status']})
    return {'route_id':route_id,'added':added,'preserved_phases':skipped,'access_text_candidates':suggestions}
