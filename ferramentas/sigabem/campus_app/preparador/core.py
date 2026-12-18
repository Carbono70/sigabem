"""Local preparation domain. Source maps are immutable; nothing approves field use."""
from __future__ import annotations
import copy, hashlib, io, json, math, re, subprocess, sys, uuid, wave, zipfile
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
CAMPUS = BASE.parent
sys.path.insert(0, str(CAMPUS))
from compile_map import alternatives, POI_IDS
from route_network import preferred_step_ids,build_graph,continuous,conditions,warning,route_options
import editorial
import localities
import source_context
import navigation_texts
import guidance_transitions
import locality_selection
import project_model
from route_presentation_rules import route_title

def now(): return datetime.now(timezone.utc).isoformat()
def digest(data): return hashlib.sha256(data).hexdigest()
def encoded(data): return json.dumps(project_model.persistable(data), ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
def uid(): return uuid.uuid4().hex[:16]
def require(ok, message):
    if not ok: raise ValueError(message)
def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(encoded(value)); tmp.replace(path)

def new_project(name='Novo pacote'):
    return {'id':uid(), 'revision':0, 'name':name, 'package_id':'gragoata-'+uid(),
            'version':'1.0.0', 'location':'Campus do Gragoatá, Niterói — RJ',
            'description':'', 'source':None, 'selected_poi_ids':[], 'alternatives_per_pair':3, 'routes':[], 'library':[],
            'voice':{'id':'ana', 'speed':1.15, 'steps':10, 'dictionary':[]}, 'audio':{}, 'created_at':now()}

def import_source(data, filename):
    """Accept editor GeoJSON/portable exports and the existing sanitized snapshot."""
    require(len(data)<=50*1024*1024, 'Fonte acima de 50 MB.')
    raw = None;map_metadata=None;cover_images=None
    if data[:2] == b'PK':
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            require(len(z.infolist())<=5000 and sum(x.file_size for x in z.infolist())<=200*1024*1024, 'Exportação excessiva.')
            require(len(z.namelist())==len(set(z.namelist())), 'Entradas duplicadas.')
            meta=json.loads(z.read('manifest.json'))
            require(meta.get('format')=='gragoata-portable', 'Use o ZIP portátil do editor, não um pacote do aplicativo.')
            records=json.loads(z.read('records.json')); project=meta['project'];map_metadata=copy.deepcopy(meta.get('map_metadata'));cover_images=copy.deepcopy(meta.get('cover_images'))
    else:
        raw=json.loads(data.decode('utf-8-sig'))
        if raw.get('type')=='FeatureCollection':
            ext=raw.get('gragoata',{}); project=ext.get('project',{});map_metadata=copy.deepcopy(ext.get('map_metadata'));cover_images=copy.deepcopy(ext.get('cover_images'))
            require(project and ext.get('coordinate_system')=='EPSG:4326', 'Exige GeoJSON do editor com extensão gragoata e EPSG:4326.')
            records=copy.deepcopy(ext.get('records',[]))
            for f in raw['features']:
                props=copy.deepcopy(f.get('properties',{})); meta=props.pop('_gragoata',{})
                records.append({**meta,'id':f['id'],'data':{**props,'geometry':f['geometry']}})
        else:
            require(all(k in raw for k in ['project_id','revision','pois','nodes','segments']), 'Fonte não reconhecida. Use GeoJSON completo ou ZIP portátil do editor.')
            snapshot=copy.deepcopy(raw); records=None
    if records is not None:
        require(project.get('revision') is not None, 'Revisão da fonte ausente.')
        records=[r for r in records if not r.get('deleted')]
        require(len({r['id'] for r in records})==len(records), 'IDs duplicados na fonte.')
        nodes={r['id']:r['data']['coordinate'] for r in records if r.get('kind')=='node' and 'coordinate' in r['data']}
        segments=[{'id':r['id'], **r['data']} for r in records if r.get('layer_id')=='rotas' and r['data'].get('geometry',{}).get('type')=='LineString']
        known={v:k for k,v in POI_IDS.items()}; pois=[]
        for r in records:
            d=r['data']
            # Symbols are the POI records; labels/photos are representations, not POIs.
            is_poi = (r.get('layer_id') in ['poi', 'poi-simbolos'] or
                      'poi_active' in d or 'poi_destination' in d or r['id'] in known)
            if is_poi and r.get('kind') not in ['photo','label'] and d.get('geometry',{}).get('type')=='Point':
                pois.append({'id':known.get(r['id'],r['id']), 'source_id':r['id'], 'name':d.get('display_name') or d.get('name') or r['id'],
                             'coordinates':d['geometry']['coordinates'], 'source_node_id':d.get('navigation_node_id') or d.get('node_id'),
                             'active':d.get('poi_active'), 'destination':d.get('poi_destination'), 'reference':d.get('poi_reference'), 'description':d.get('description'),
                             'source_metadata':copy.deepcopy(d)})
        snapshot={'project_id':project['id'],'project_name':project.get('name','Mapa'), 'revision':project['revision'],'nodes':nodes,'segments':segments,'pois':pois}
        snapshot['node_metadata']={r['id']:copy.deepcopy(r['data']) for r in records if r.get('kind')=='node'}
        snapshot['buildings']=[{'id':r['id'],'name':r['data'].get('display_name') or r['data'].get('name'), 'geometry':copy.deepcopy(r['data']['geometry'])} for r in records if r.get('layer_id')=='edificacoes-contornos' and r['data'].get('geometry',{}).get('type') in ['Polygon','MultiPolygon']]
        snapshot['locality_context']=source_context.from_records(records)
        snapshot['navigation_texts']=navigation_texts.from_map_records(records,snapshot['revision'])
        snapshot['segment_revisions']={r['id']:r['rev'] for r in records if r['id'] in {s['id'] for s in segments} and type(r.get('rev')) is int}
        snapshot['segment_native_sha256']={r['id']:digest(encoded({k:r[k] for k in ('id','rev','data')})) for r in records if r['id'] in snapshot['segment_revisions']}
        snapshot['guidance_context']={'contract_version':guidance_transitions.CONTRACT,'schema_version':1}
        snapshot['photo_catalog']=[copy.deepcopy(r) for r in records if r.get('kind')=='photo']
        if map_metadata is not None:snapshot['map_metadata']=map_metadata
        if cover_images is not None:snapshot['cover_images']=cover_images
    require(snapshot['segments'] and snapshot['pois'], 'Fonte sem segmentos táteis ou pontos de interesse.')
    for group in ['segments','pois']:
        require(len({x['id'] for x in snapshot[group]})==len(snapshot[group]), 'IDs duplicados: '+group)
    for pt in snapshot['nodes'].values():
        require(len(pt)==2 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in pt) and -180<=pt[0]<=180 and -90<=pt[1]<=90, 'Coordenada inválida.')
    graph,coords,edges,issues=build_graph(snapshot)
    require(edges, 'Nenhum segmento possui conectividade explícita utilizável.')
    return {'filename':Path(filename).name,'sha256':digest(data),'imported_at':now(),'snapshot':snapshot,'issues':issues,'importer_version':4}

def selected_pois(project):
    if 'selected_locality_ids' in project:return locality_selection.access_pois(project)
    # Legacy projects retain only their actual route endpoints, never a fixed A/B/C list.
    return project.get('selected_poi_ids',list(dict.fromkeys(x for r in project['routes'] for x in [r['origin'],r['destination']])))

def check_selection(project, ids):
    known={p['id'] for p in project['source']['snapshot']['pois']} if project.get('source') else set()
    require(isinstance(ids,list) and all(isinstance(x,str) for x in ids) and len(ids)==len(set(ids)) and set(ids)<=known,'Seleção de pontos inválida.')
    used={x for r in project['routes'] for x in [r['origin'],r['destination']]}
    require(used<=set(ids),'Um ponto já usado em um trajeto não pode ser desmarcado. Remova o trajeto primeiro.')

def source_diagnostics(source):
    snapshot=source['snapshot']; segments={s['id']:s for s in snapshot['segments']}
    graph,_,_,issues=build_graph(snapshot); result=[]
    descriptions={
        'endpoint_without_explicit_node':('Extremidade sem nó de conexão','Esta ponta do segmento não informa a qual nó pertence. Ela não será ligada a outro caminho só por parecer próxima.','Confira essa extremidade no editor do mapa e cadastre a ligação correta, se houver.'),
        'node_coordinate_mismatch':('Nó ausente ou posição inconsistente','O nó indicado não existe na fonte ou sua posição não coincide com a ponta do segmento. Este segmento fica fora da busca de trajetos.','Confira o nó e a geometria no editor do mapa; depois exporte novamente.'),
        'stairs_excluded':('Escada fora da busca','Este segmento está cadastrado como escada e não participa da rede de caminhos usada pelo preparador.','Nenhuma correção é necessária se o cadastro de escada estiver correto.')}
    for issue in issues:
        s=segments.get(issue['segment_id'],{}); title,explanation,action=descriptions.get(issue['issue'],('Observação do mapa','Confira o diagnóstico original nos detalhes.','Revise o cadastro no editor.'))
        end=issue.get('end'); coords=(s.get('geometry') or {}).get('coordinates',[])
        result.append({'segment_id':issue['segment_id'],'number':s.get('number',issue.get('number')),
                       'end':end,'end_label':{'nodeA':'Extremidade A (início da geometria)','nodeB':'Extremidade B (fim da geometria)'}.get(end,'Segmento inteiro'),
                       'coordinate':(coords[0] if end=='nodeA' else coords[-1]) if end in ['nodeA','nodeB'] and coords else None,
                       'title':title,'explanation':explanation,'action':action,'original':issue})
    connections={}
    for poi in snapshot['pois']:
        node=poi.get('source_node_id')
        connections[poi['id']]=('connected' if 'node:'+str(node) in graph else 'outside_network' if node in snapshot['nodes'] else 'missing_node' if node else 'unlinked')
    return {'items':result,'affected_segments':len({i['segment_id'] for i in issues}),'connections':connections}

def require_endpoints(project, origin, destination):
    pois={x['id']:x for x in project['source']['snapshot']['pois']}
    require(origin in pois and destination in pois and origin!=destination,'Selecione origem e destino distintos.')
    selected=set(selected_pois(project))
    for key in [origin,destination]:
        require(key in selected,'Selecione “'+pois[key]['name']+'” na lista de pontos deste pacote.')
        require(pois[key].get('source_node_id'),'“'+pois[key]['name']+'” está selecionado, mas não tem nó de conexão cadastrado no mapa. Cadastre a ligação no editor e importe a nova revisão.')
        problem=source_context.endpoint_issue(project,key,'origin' if key==origin else 'destination')
        require(problem is None,problem)
    return pois

def route_path(project, origin, destination, ids, _edges=None):
    s=project['source']['snapshot']; pois=require_endpoints(project,origin,destination)
    edges=_edges if _edges is not None else build_graph(s)[2]
    node='node:'+pois[origin]['source_node_id']; end='node:'+pois[destination]['source_node_id']; oriented=[]
    require(ids and len(ids)==len(set(ids)), 'O trajeto deve ter segmentos sem repetição.')
    for sid in ids:
        require(sid in edges, 'Segmento ausente ou inválido: '+sid)
        e=edges[sid]; require(node in [e['a'],e['b']], 'Desconexão no segmento '+str(e.get('number',sid)))
        forward=node==e['a']; node=e['b'] if forward else e['a']
        oriented.append({'id':sid,'number':e.get('number'),'forward':forward,'end_node':node,'length_m':e['length_m']})
    require(node==end, 'O último segmento não termina no nó do destino.')
    return oriented

def alternative_limit(project):
    value=project.get('alternatives_per_pair',3)
    require(type(value) is int and 1<=value<=20,'Informe de 1 a 20 alternativas por par de pontos.')
    return value

def candidates(project, origin, destination, _graph=None):
    require(project.get('source'), 'Importe uma fonte primeiro.')
    s=project['source']['snapshot']; pois=require_endpoints(project,origin,destination)
    g=_graph if _graph is not None else build_graph(s)[0]
    a='node:'+str(pois[origin].get('source_node_id')); b='node:'+str(pois[destination].get('source_node_id'))
    require(a in g and b in g, 'Origem ou destino sem ligação explícita. Corrija no editor e reimporte.')
    edges=build_graph(s)[2]
    tier,found=route_options(g,edges,a,b,alternative_limit(project),allow_metric=guidance_transitions.settings(project)['allow_metric_guidance'],preferred_steps=preferred_step_ids(project))
    variants=[];diagnostics=[]
    if bcg_pair(project,origin,destination):
        from route_network import feature_alternative
        for feature,label in [('rampa','ramp'),('escada','stairs')]:
            choice=feature_alternative(g,edges,a,b,feature,allow_metric=guidance_transitions.settings(project)['allow_metric_guidance'])
            if choice:variants.append(choice)
            else:diagnostics.append({'variant':label,'issue':'no_explicit_variant_found','message':('Rampa' if label=='ramp' else 'Escada')+': não foi encontrado caminho simples por nós explícitos com essa condição e as preferências atuais. Confira vínculos e condições no Editor.'})
    result=[];seen=set()
    for r in variants+found:
        key=tuple(r['edges'])
        if key in seen:continue
        seen.add(key);es=[edges[sid] for sid in r['edges']]
        actual='barriers' if any(e.get('escada') is True or e.get('acessivel') is False for e in es) else 'continuous' if all(continuous(e) for e in es) else 'discontinuous'
        result.append({'segment_ids':r['edges'],'distance_m':round(r['cost'],1),'fallback':actual!='continuous','connectivity_tier':actual,'access_variant':r.get('access_variant'),'variant_diagnostics':diagnostics,'warning':warning(es)})
    return result[:max(alternative_limit(project),len(variants))]

def bcg_pair(project,origin,destination):
    config=project.get('locality_configuration') or {};place_id='locality/0481222c-62ef-5615-8b75-956312908daa'
    # Explicit native identity / documented representation, never matching a name or proximity.
    ids={l['id'] for l in config.get('localities',[]) if l['id']==place_id or 'final/GRG-FINAL-REF-GRG-PMN-493020' in l.get('representation_ids',[])}
    services={s['access_id'] for s in config.get('access_services',[]) if s['locality_id'] in ids and s['review_status']=='confirmed'}
    configured=any(a['poi_id'] in (origin,destination) and a['id'] in services for a in config.get('accesses',[]))
    documented_access=any(p['id'] in (origin,destination) and p.get('source_id',p['id'])=='final/GRG-FINAL-POI-GRA-NO-017' for p in project['source']['snapshot']['pois'])
    return configured or documented_access

def add_route(project, origin, destination, ids, title, _edges=None, _library=None):
    path=route_path(project,origin,destination,ids,_edges)
    names={x['id']:x['name'] for x in project['source']['snapshot']['pois']}
    r={'id':uid(),'origin':origin,'destination':destination,'title':title or route_title(names[origin],names[destination]),
       'segment_ids':ids, 'path':path, 'overview':'','farewell':'Até a próxima. Siga Bem!',
       'ready':False,'sections':[{'id':uid(),'title':'Trecho 1','segment_ids':ids[:],'text':'','reviewed':False}],
       'instructions':{sid:{'text':'','reviewed':False} for sid in ids}}
    if bcg_pair(project,origin,destination):
        chosen=[x for x in project['source']['snapshot']['segments'] if x['id'] in ids]
        r['access_variant']='stairs' if any(x.get('escada') is True for x in chosen) else 'ramp' if any(x.get('rampa') is True for x in chosen) else 'approach_pending'
    project['routes'].append(r)
    if project_model.structured(project):
        import visual_workflow
        visual_workflow.describe_new_route(project,r)
    else:editorial.suggest(project,r,shared=_library)
    return r

def add_all_routes(project, progress=None, library=None):
    if 'selected_locality_ids' in project:return locality_selection.add_routes(project,progress,library)
    require(project.get('source'),'Importe uma fonte primeiro.')
    ids=selected_pois(project);check_selection(project,ids)
    require(len(ids)>=2,'Selecione pelo menos dois pontos de interesse.')
    limit=alternative_limit(project); graph,_,edges,_=build_graph(project['source']['snapshot'])
    names={x['id']:x['name'] for x in project['source']['snapshot']['pois']}
    result={'pairs':len(ids)*(len(ids)-1),'limit':limit,'added':0,'existing':0,'unavailable':0,'details':[]}
    for origin in ids:
        for destination in ids:
            if origin==destination:continue
            existing=[r for r in project['routes'] if r['origin']==origin and r['destination']==destination]
            special=bcg_pair(project,origin,destination);pair_limit=max(limit,2) if special else limit
            segment_map={s['id']:s for s in project['source']['snapshot']['segments']}
            variants={('stairs' if any(segment_map.get(s,{}).get('escada') is True for s in r['segment_ids']) else 'ramp' if any(segment_map.get(s,{}).get('rampa') is True for s in r['segment_ids']) else None) for r in existing}
            row={'origin':names[origin],'destination':names[destination],'existing':len(existing),'added':0,'reason':''}
            result['existing']+=len(existing)
            if len(existing)>=pair_limit and (not special or {'ramp','stairs'}<=variants):
                row['reason']='Quantidade já atendida; trajetos existentes preservados.'
            else:
                try:
                    found=candidates(project,origin,destination,graph)
                    if found and found[0].get('variant_diagnostics'):row['variant_diagnostics']=copy.deepcopy(found[0]['variant_diagnostics']);row['reason']=' '.join(x['message'] for x in row['variant_diagnostics'])
                    sequences={tuple(r['segment_ids']) for r in existing}
                    for index,c in enumerate(found,1):
                        needed=special and c.get('access_variant') in ('ramp','stairs') and c['access_variant'] not in variants
                        if len(existing)+row['added']>=pair_limit and not needed:continue
                        key=tuple(c['segment_ids'])
                        if key in sequences:continue
                        label={'ramp':'via rampa','stairs':'via escada'}.get(c.get('access_variant'),'alternativa '+str(index))
                        add_route(project,origin,destination,c['segment_ids'],route_title(names[origin],names[destination],label),edges,library)
                        variants.add(c.get('access_variant'))
                        sequences.add(key);row['added']+=1;result['added']+=1
                    if not found:row['reason']='Nenhum caminho conectado entre estes pontos.'
                    elif len(existing)+row['added']<limit:row['reason']='Há menos alternativas conectadas que a quantidade solicitada.'
                except ValueError as e:row['reason']=str(e)
            if not existing and not row['added']:result['unavailable']+=1
            result['details'].append(row)
            if progress:progress(len(result['details']),result['pairs'],row['origin']+' → '+row['destination'])
    project['last_bulk_routes']=result
    return result

def route_overview(route):
    from route_presentation_rules import with_section_count
    return with_section_count(route['overview'],route)

def texts(project):
    result=[]
    for r in project['routes']:
        result += [{'id':r['id']+'-overview','text':route_overview(r),'label':r['title']+' · descrição'},
                   {'id':r['id']+'-farewell','text':r['farewell'],'label':r['title']+' · despedida'}]
        for sec in r['sections']: result.append({'id':sec['id'],'text':sec['text'],'label':r['title']+' · '+sec['title']})
        for sid in r['segment_ids']: result.append({'id':r['id']+'-'+sid,'text':r['instructions'][sid]['text'],'label':r['title']+' · segmento '+str(next(x['number'] for x in r['path'] if x['id']==sid))})
    return result+navigation_texts.texts(project)

def voice_settings(p):
    v=p['voice']; require(v['id']=='ana','Voz indisponível. Nenhuma substituição automática será feita.')
    require(isinstance(v['speed'],(int,float)) and .75<=v['speed']<=1.5,'Ritmo deve ficar entre 0,75 e 1,50.')
    require(v['steps']==10,'Este perfil utiliza 10 passos.')
    seen=set()
    for item in v['dictionary']:
        require(isinstance(item.get('written'),str) and item['written'].strip() and isinstance(item.get('spoken'),str) and item['spoken'].strip(), 'Pronúncia precisa de grafia e fala.')
        require(item['written'].casefold() not in seen,'Grafia duplicada no dicionário.'); seen.add(item['written'].casefold())
    return v

def synthesis_text(text, v):
    entries={x['written'].casefold():x['spoken'] for x in v['dictionary'] if x.get('approved')}
    if not entries: return text
    pattern=r'(?<!\w)(?:'+ '|'.join(re.escape(k) for k in sorted(entries,key=len,reverse=True))+r')(?!\w)'
    return re.sub(pattern,lambda m:entries[m.group().casefold()],text,flags=re.I)

def audio_spec(p, text, model):
    v=voice_settings(p)
    return {'text':text,'synthesis_text':synthesis_text(text,v),'voice':'ana','provider_voice_id':'F3',
            'speed':v['speed'],'steps':10,'seed':42,'dictionary':v['dictionary'], 'model_fingerprint':model['fingerprint']}

def validate(p, audio_dir=None, model=None, *, interface_test_without_listening=False,_skip_workflow=False,interface_test_only=False):
    errors=[]; warnings=[]; audio_hash_cache={}
    def err(s): errors.append(s)
    if not p.get('source'): return {'errors':['Importe uma fonte cartográfica.'],'warnings':[]}
    if project_model.structured(p) and not _skip_workflow:
        import visual_workflow
        try:visual_workflow.require_approved(p,'release')
        except ValueError as e:err(str(e))
    poi_ids=[x.get('id') for x in p['source']['snapshot']['pois']]
    if any(not isinstance(x,str) or not x.strip() for x in poi_ids):err('Identificador de ponto vazio ou inválido.')
    elif len(set(poi_ids))!=len(poi_ids):err('Identificadores de pontos duplicados.')
    try: check_selection(p,selected_pois(p))
    except ValueError as e: err(str(e))
    if 'selected_locality_ids' in p:
        try:locality_selection.validate(p,p['selected_locality_ids'])
        except ValueError as e:err(str(e))
    try:guidance_transitions.settings(p);guidance_transitions.export_extension(p)
    except (ValueError,KeyError,TypeError) as e:err('Transições de orientação: '+str(e))
    guidance_pending=guidance_transitions.route_requirements(p)
    for issue in guidance_pending:
        message='Transições de orientação: '+issue['route_id']+' / '+issue['segment_id']+' / '+issue['issue']
        (warnings.append if interface_test_only else err)(message)
    warnings.extend(i['message'] for i in source_context.issues(p) if 'message' in i)
    try:
        extra=navigation_texts.export_extension(p)
        for entry in (extra or {}).get('entries',[]):
            aid=navigation_texts.audio_id(entry);a=p.get('audio',{}).get(aid)
            if not a:err('Áudio de texto de navegação ausente: '+entry['id']);continue
            if not a.get('reviewed') and not interface_test_without_listening:err('Falta aprovar a escuta: '+entry['id'])
            if model and a.get('spec')!=audio_spec(p,entry['text'],model):err('Áudio de texto de navegação desatualizado: '+entry['id'])
            if a.get('reuse_contract'):
                import audio_reuse
                audio_reuse.validate_record(p,a,entry['text'],audio_dir,model,audio_hash_cache)
                continue
            if audio_dir:
                file=audio_dir/(a['key']+'.wav')
                if not file.is_file() or digest(file.read_bytes())!=a.get('sha256'):err('Integridade do áudio de navegação inválida: '+entry['id'])
    except (ValueError,KeyError) as error:err(str(error))
    if source_context.role_review_required(p) and p.get('locality_configuration') is None:err('Revise a configuração explícita de localidades antes de exportar os metadados novos; não existe migração nativa automática.')
    try: voice_settings(p)
    except (ValueError,KeyError,TypeError) as e: err(str(e))
    if not p.get('name','').strip() or not p.get('description','').strip(): err('Preencha nome e descrição do pacote.')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,100}',p.get('package_id','')): err('Identificador do pacote inválido.')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,60}',p.get('version','')): err('Versão inválida.')
    if not p['routes']: err('Crie pelo menos um trajeto.')
    validation_edges=build_graph(p['source']['snapshot'])[2]
    all_ids=[]
    for r in p['routes']:
        label=r['title'] or r['id']; all_ids.append(r['id'])
        try: route_path(p,r['origin'],r['destination'],r['segment_ids'],_edges=validation_edges)
        except (ValueError,KeyError) as e: err(label+': '+str(e))
        flat=[sid for sec in r['sections'] for sid in sec['segment_ids']]
        if flat!=r['segment_ids'] or any(not s['segment_ids'] for s in r['sections']): err(label+': trechos devem particionar a sequência sem lacunas ou repetições.')
        all_ids += [s['id'] for s in r['sections']]
        if not r['ready']: warnings.append(label+': em preparação; somente consulta no aplicativo.')
        if r['ready']:
            items=[('Trecho '+str(i+1)+' — '+sec['title'],sec) for i,sec in enumerate(r['sections'])]
            items += [('Segmento '+str(next((x['number'] for x in r['path'] if x['id']==sid),sid)),r['instructions'].get(sid,{})) for sid in r['segment_ids']]
            pending=editorial.issues(r)
            unreviewed=sum(not it.get('reviewed') for _,it in items)
            if pending:
                err(label+': '+'; '.join(x['location']+' ['+('checkpoint' if x['kind']=='checkpoint' else 'deslocamento')+']: '+x['message'] for x in pending))
            elif unreviewed:
                err(label+': '+str(unreviewed)+' textos ainda sem aprovação editorial. Em Roteiro, use Aprovar todos os roteiros para registrar a revisão em lote. Habilitar para teste não aprova os textos.')
        required=[t for t in texts({'routes':[r]}) if r['ready'] or t['id']==r['id']+'-overview']
        for t in required:
            if not t['text'].strip(): err(t['label']+': texto vazio.'); continue
            a=p['audio'].get(t['id'])
            if not a: err(t['label']+': áudio ausente.'); continue
            if model and a.get('key')!=digest(encoded(audio_spec(p,t['text'],model))): err(t['label']+': áudio desatualizado.'); continue
            if a.get('reuse_contract'):
                import audio_reuse
                try:audio_reuse.validate_record(p,a,t['text'],audio_dir,model,audio_hash_cache)
                except (ValueError,KeyError,wave.Error) as e:err(t['label']+': '+str(e))
                if not a.get('reviewed'):
                    (warnings.append if interface_test_without_listening else err)(t['label']+': escuta pendente.')
                continue
            if audio_dir:
                file=audio_dir/(a['key']+'.wav')
                if a['key'] not in audio_hash_cache:audio_hash_cache[a['key']]=digest(file.read_bytes()) if file.is_file() else None
                if audio_hash_cache[a['key']]!=a['sha256']: err(t['label']+': integridade do áudio inválida.')
                else:
                    try:
                        # The SHA is already checked once per recording. Repeated
                        # references need not reopen the same WAV thousands of times.
                        header_key=('wav_header',a['key'])
                        if header_key not in audio_hash_cache:
                            with wave.open(str(file),'rb') as wav:
                                require(wav.getnframes()>0 and wav.getnchannels()>0 and wav.getframerate()>0,'WAV vazio.')
                            audio_hash_cache[header_key]=True
                    except (ValueError,wave.Error,EOFError): err(t['label']+': WAV ilegível ou vazio.')
            if not a.get('reviewed'):
                if interface_test_without_listening: warnings.append(t['label']+': escuta pendente; liberação explícita somente para teste da interface.')
                else: err(t['label']+': falta aprovar a escuta.')
    if len(set(all_ids))!=len(all_ids): err('IDs de trajetos/trechos duplicados.')
    warnings += ['Pacote de ensaio: revisão editorial e conectividade não comprovam condições em campo.',
                 'Comprimentos estimados pela geometria; sentidos de circulação não certificados.']
    return {'errors':errors,'warnings':warnings,'pending_guidance_review':guidance_pending,'editorial_issues':[{'route_id':r['id'],'title':r['title'],'items':editorial.issues(r)} for r in p['routes'] if editorial.issues(r)]}

def minimum_app_version(p):
    import audio_reuse
    versions=['0.8.0' if any(i not in ['A','B','C'] for i in selected_pois(p)) else '0.6.0']
    if audio_reuse.enabled(p):versions.append(audio_reuse.MIN_APP_VERSION)
    if p.get('guidance_events'):versions.append(guidance_transitions.MIN_APP_VERSION)
    if p.get('locality_configuration') is not None:versions.append('0.14.0')
    if p.get('locality_configuration') and localities.requires_unit_selection(p['locality_configuration']):versions.append('0.13.0')
    if source_context.role_review_required(p):versions.append('0.14.0')
    if p.get('navigation_texts',{}).get('bindings'):versions.append(navigation_texts.MIN_APP_VERSION)
    for value in [p.get('min_app_version'),p.get('compatibility',{}).get('min_app_version')]:
        if value is not None:
            require(isinstance(value,str) and re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)',value),'Versão mínima do aplicativo inválida.')
            versions.append(value)
    return max(versions,key=lambda v:tuple(map(int,v.split('.'))))

def make_manifest(p, model):
    require(not source_context.role_review_required(p) or p.get('locality_configuration') is not None,'Configuração de localidades revisada é obrigatória para transportar a lista compartilhada de origem e destino.')
    s=p['source']['snapshot']; used={x for r in p['routes'] for x in r['segment_ids']}; poi_ids=set(selected_pois(p))
    if p.get('locality_configuration') is not None:poi_ids.update(a['poi_id'] for a in p['locality_configuration']['accesses'])
    m={'format':'campus-accessible-navigation','schema_version':2,'package_id':p['package_id'],'package_version':p['version'],
       'campus_id':s['project_id'],'map_name':p['name'],'source_revision':s['revision'],'generated_at':now(),
       'publication_status':'interface_test','map_info':{'location':p['location'],'description':p['description'],'institution':'Universidade Federal Fluminense (UFF)','created_at':now()},
       'source_info':{k:v for k,v in p['source'].items() if k not in ['snapshot','issues']},
       'compatibility':{'app_id':'sigabem','min_app_version':minimum_app_version(p),'required_features':['map-info-v1','recorded-audio-v1','voice-info-v1']},
       'voice_info':{**model['voice_info'],'speed':p['voice']['speed'],'total_steps':10},
       'pois':[{**x,'source_flags':{'active':x.get('active'),'destination':x.get('destination')},'active':x.get('active') is not False if source_context.role_review_required(p) else True,'destination':source_context.destination_state(p,x['id'])=='included'} for x in s['pois'] if x['id'] in poi_ids],'segments':[x for x in s['segments'] if x['id'] in used],
       'routes':[],'sections':[],'instructions':[],'audio':[]}
    needed=[];manifest_edges=build_graph(s)[2]
    for r in p['routes']:
        path=route_path(p,r['origin'],r['destination'],r['segment_ids'],_edges=manifest_edges)
        out={'id':r['id'],'origin':r['origin'],'destination':r['destination'],'title':r['title'],'overview':route_overview(r),
             'overview_audio_id':r['id']+'-overview','status':'draft','eligible':False,'interface_test':r['ready'],
             'distance_m':round(sum(x['length_m'] for x in path),1),'distance_method':'estimated_polyline_between_linked_entrances',
             'estimated_time_minutes':None,'recommendation_reason':None,'conditions':conditions([next(s for s in p['source']['snapshot']['segments'] if s['id']==sid) for sid in r['segment_ids']]), 'section_ids':[], 'instruction_ids':[],
             'segment_ids':r['segment_ids'],'segment_numbers':[x['number'] for x in path], 'oriented_path':path}
        if r.get('access_variant'):out['access_variant']=r['access_variant']
        for endpoint in ('origin','destination'):
            if r.get(endpoint+'_locality_id'):out[endpoint+'_locality_id']=r[endpoint+'_locality_id']
            if r.get(endpoint+'_parent_locality_id'):out[endpoint+'_parent_locality_id']=r[endpoint+'_parent_locality_id']
        needed.append(out['overview_audio_id'])
        if r['ready']:
            out.update(farewell_text=r['farewell'],farewell_audio_id=r['id']+'-farewell'); needed.append(out['farewell_audio_id'])
            for sec in r['sections']:
                ids=[r['id']+'-'+sid for sid in sec['segment_ids']]
                m['sections'].append({'id':sec['id'],'title':sec['title'],'text':sec['text'],'instruction_ids':ids,'audio_id':sec['id']})
                needed.append(sec['id']); out['section_ids'].append(sec['id']); out['instruction_ids']+=ids
                for sid,iid in zip(sec['segment_ids'],ids):
                    m['instructions'].append({'id':iid,'text':r['instructions'][sid]['text'],'section_id':sec['id'],'segment_id':sid,'confirmable':r['instructions'][sid].get('confirmable',sid==sec['segment_ids'][-1]),'audio_id':iid}); needed.append(iid)
        m['routes'].append(out)
    extension=navigation_texts.export_extension(p)
    if extension:
        m['navigation_texts']=extension
        m['compatibility']['required_features'].append(navigation_texts.CONTRACT)
        needed.extend(e['audio_id'] for e in extension['entries'])
    guidance=guidance_transitions.export_extension(p)
    if guidance:
        m['guidance_transitions']=guidance
        m['segment_revisions']=copy.deepcopy(s['segment_revisions'])
        m['segment_provenance']=guidance_transitions.provenance(p,guidance)
        m['compatibility']['required_features'].append(guidance_transitions.CONTRACT)
    # The app forbids duplicate audio paths: aliases resolve to one canonical entry.
    aliases={}; canonical={}
    catalog={t['id']:t for t in texts(p)}
    import audio_reuse
    if audio_reuse.enabled(p):aliases=audio_reuse.append_manifest(p,m,needed,catalog)
    else:
        for aid in needed:
            a=p['audio'][aid]; key=a['key']; aliases[aid]=canonical.setdefault(key,aid)
            if aliases[aid]!=aid: continue
            m['audio'].append({'id':aid,'path':'audio/'+key+'.wav','text':catalog[aid]['text'], 'text_hash':digest(catalog[aid]['text'].encode()),
                               'sha256':a['sha256'],'duration_seconds':a['duration_seconds'],'mime_type':'audio/wav','synthesis':a['spec']})
    for it in m['routes']+m['sections']+m['instructions']+(m.get('navigation_texts') or {}).get('entries',[]):
        for k in ['audio_id','overview_audio_id','farewell_audio_id']:
            if k in it: it[k]=aliases[it[k]]
    if p.get('locality_configuration') is not None:
        m['locality_catalog'] = localities.manifest_extension(p)
        m['locality_navigation'] = localities.navigation_extension(p)
        m['compatibility']['required_features'].append('locality-navigation-v1')
        m['compatibility']['required_features'].extend([localities.UNIT_FEATURE,source_context.ROLE_FEATURE])
    if source_context.role_review_required(p):
        m['locality_context']=copy.deepcopy(s.get('locality_context',source_context.from_records([])))
        m['role_review']={'contract_version':source_context.ROLE_FEATURE,'origin_policy_status':source_context.SELECTION_POLICY,'issues':source_context.issues(p)}
    if project_model.structured(p):
        import visual_workflow
        m['preparation']=visual_workflow.export_metadata(p)
        m['visual_subgraph']=visual_workflow.source_subgraph(p)
        for route in m['routes']:
            ids=route['section_ids'];route['section_roles']=[{'section_id':id,'role':'single' if len(ids)==1 else 'initial' if i==0 else 'final' if i==len(ids)-1 else 'intermediate'} for i,id in enumerate(ids)]
    return m

def export_package(p, root, model, *, test_release_authorization=None):
    if test_release_authorization is not None:
        require(test_release_authorization.get('scope')=='interface_test_without_listening' and bool(test_release_authorization.get('authorized_at')) and bool(test_release_authorization.get('user_statement')), 'Autorização explícita de teste ausente.')
    report=validate(p,root/'audio',model,interface_test_without_listening=test_release_authorization is not None,interface_test_only=bool(test_release_authorization and test_release_authorization.get('interface_test_only') is True)); require(not report['errors'],'\n'.join(report['errors']))
    m=make_manifest(p,model); out=root/'exports'; out.mkdir(exist_ok=True)
    if test_release_authorization is not None:
        m['audio_review']={'status':'listening_pending','release_authorization':test_release_authorization,'unreviewed_text_ids':[t['id'] for t in texts(p) if not p['audio'].get(t['id'],{}).get('reviewed')]}
    if test_release_authorization and test_release_authorization.get('interface_test_only') is True:
        require(m['publication_status']=='interface_test' and all(r['eligible'] is False and r['status']=='draft' for r in m['routes']),'Pendências físicas só podem acompanhar rotas de ensaio não elegíveis.')
        m['pending_guidance_review']=report['pending_guidance_review']
    name=p['package_id']+'-'+p['version']+'.zip'; target=out/name
    require(not target.exists(),'Esta versão já existe. Escolha outra versão.')
    files={'manifest.json':encoded(m),'MAPA.txt':(p['name']+'\n'+p['location']+'\n\n'+p['description']+'\n\nEnsaio de interface. Rotas não liberadas para caminhada.\n').encode(),
           'VOZ-LICENCA.txt':model['license'].encode(),'modelo-inventario.json':encoded(model['inventory'])}
    delivery=p.get('distribution_format','mp3')
    require(delivery in ['mp3','wav'],'Formato de distribuição inválido.')
    if delivery=='mp3':
        from mp3_distribution import encode_manifest
        files.update(encode_manifest(m,root/'audio',root/'distribution-audio',compact=bool(test_release_authorization and test_release_authorization.get('compact_audio') is True),quality=p.get('distribution_audio_quality')))
    else:
        for a in m['audio']: files[a['path']]=(root/'audio'/Path(a['path']).name).read_bytes()
    max_zip=(256 if delivery=='mp3' else 50)*1024*1024
    max_expanded=(512 if delivery=='mp3' else 200)*1024*1024
    max_entries=5000 if delivery=='mp3' else 2000
    if test_release_authorization is not None:
        files['REVISAO-DE-ESCUTA.json']=encoded(m['audio_review'])
        files['MAPA.txt']+='\nExportação autorizada somente para teste de interface, sem revisão de escuta dos áudios alterados. Não constitui aprovação de escuta nem validação em campo.\n'.encode('utf-8')
    from review_resources import attach
    attach(p,m,files)
    import map_media
    map_media.attach(p,m,files,root)
    files['manifest.json']=encoded(m)
    files['integridade.json']=encoded({k:digest(v) for k,v in files.items()})
    require(len(files)<=max_entries and sum(map(len,files.values()))<=max_expanded,'Pacote ultrapassa limites do aplicativo.')
    temp=out/(uid()+'.pending.zip')
    try:
        with zipfile.ZipFile(temp,'x',zipfile.ZIP_DEFLATED) as z:
            for k,v in files.items(): z.writestr(k,v,compress_type=zipfile.ZIP_STORED if k.endswith(".mp3") else zipfile.ZIP_DEFLATED)
        distribution_audio=None
        if delivery=='wav' and temp.stat().st_size>50*1024*1024:
            from distribution_audio import compact
            distribution_audio=compact(m,files)
            attach(p,m,files)
            files['manifest.json']=encoded(m)
            files['integridade.json']=encoded({k:digest(v) for k,v in files.items() if k!='integridade.json'})
            with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
                for k,v in files.items():z.writestr(k,v,compress_type=zipfile.ZIP_STORED if k.endswith(".mp3") else zipfile.ZIP_DEFLATED)
        if delivery=='mp3' and (temp.stat().st_size>50*1024*1024 or sum(map(len,files.values()))>200*1024*1024 or len(files)>2000):
            m['compatibility']['required_features'].append('large-package-v1')
            files['manifest.json']=encoded(m)
            files['integridade.json']=encoded({k:digest(v) for k,v in files.items() if k!='integridade.json'})
            with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
                for k,v in files.items():z.writestr(k,v,compress_type=zipfile.ZIP_STORED if k.endswith(".mp3") else zipfile.ZIP_DEFLATED)
        require(len(files)<=max_entries and sum(map(len,files.values()))<=max_expanded,'Pacote ultrapassa limites do aplicativo.')
        require(temp.stat().st_size<=max_zip,'ZIP acima do limite de distribuição.')
        with zipfile.ZipFile(temp) as z:
            require(z.testzip() is None,'ZIP corrompido.')
            for k,h in json.loads(z.read('integridade.json')).items(): require(digest(z.read(k))==h,'Hash divergente: '+k)
        run=subprocess.run(['node',str(BASE/'validate-app.cjs'),str(temp)],capture_output=True,text=True,encoding='utf-8',timeout=300 if delivery=='mp3' else 90)
        require(run.returncode==0,'Importador do aplicativo rejeitou o pacote: '+run.stdout+run.stderr)
        evidence=json.loads(run.stdout)
        multipart=None
        # Build/verify parts before exposing a release ZIP; failed splitting must
        # not consume a version or leave a partial distribution beside exports.
        import tempfile
        with tempfile.TemporaryDirectory(prefix='multipart-staging-',dir=out) as stage:
            staged=Path(stage)/'parts';multipart_folder=out/(name+'.parts')
            if delivery=='mp3' and temp.stat().st_size>50*1024*1024:
                from multipart_distribution import split,verify
                require(not multipart_folder.exists(),'As partes desta versão já existem.')
                index=split(temp,staged,p['package_id'],p['version'])
                index['bundle']['filename']=name
                save_json(staged/'distribution.json',index)
                multipart=verify(staged)
            # Exclusive creation protects historical versions and concurrent exports.
            with target.open('xb') as f: f.write(temp.read_bytes())
            if multipart:
                try:
                    # A renamed TemporaryDirectory retains its private Windows ACL.
                    # Create delivery files under the normal export directory instead.
                    import shutil
                    multipart_folder.mkdir()
                    for part in staged.iterdir():shutil.copyfile(part,multipart_folder/part.name)
                    verify(multipart_folder)
                except Exception:
                    target.unlink();raise
        result={'delivery_format':delivery,'multipart':multipart,'filename':name,'sha256':digest(target.read_bytes()),'bytes':target.stat().st_size,'created_at':now(),'validation':report,'app_validation':evidence,'distribution_audio':distribution_audio}
        result['publication_protocol']='compatibility-v1'
        save_json(out/(name+'.report.json'),result); return result
    finally: temp.unlink(missing_ok=True)


def review_audio_batch(p,audio_dir,model,audio_ids=None):
    available={t['id']:t for t in texts(p) if t['text'].strip()}
    if audio_ids is None:audio_ids=list(available)
    require(isinstance(audio_ids,list) and bool(audio_ids) and all(isinstance(x,str) and x in available for x in audio_ids),'Selecione ao menos um áudio do pacote.')
    results=[]
    for tid in dict.fromkeys(audio_ids):
        t=available[tid];a=p['audio'].get(tid);reason=None
        if not a:reason='Áudio ausente. Gere a gravação.'
        elif a.get('key')!=digest(encoded(audio_spec(p,t['text'],model))):reason='Áudio desatualizado. Gere novamente.'
        elif a.get('reuse_contract'):
            import audio_reuse
            try:audio_reuse.validate_record(p,a,t['text'],audio_dir,model)
            except (ValueError,KeyError,wave.Error) as e:reason=str(e)
        else:
            file=audio_dir/(a['key']+'.wav')
            if not file.is_file() or digest(file.read_bytes())!=a.get('sha256'):reason='Arquivo ausente ou integridade inválida. Gere novamente.'
            else:
                try:
                    with wave.open(str(file),'rb') as wav:
                        require(wav.getnframes()>0 and wav.getnchannels()>0 and wav.getframerate()>0,'WAV vazio.')
                except (ValueError,wave.Error,EOFError):reason='Gravação inválida. Gere novamente.'
        status='pending' if reason else 'already_approved' if a.get('reviewed') else 'approved'
        if not reason:a['reviewed']=True
        results.append({'id':tid,'label':t['label'],'status':status,'reason':reason})
    report={'created_at':now(),'results':results,**{status:sum(x['status']==status for x in results) for status in ['approved','already_approved','pending']}}
    p['last_audio_batch']=report
    return report
