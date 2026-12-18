"""Local preparation domain. Source maps are immutable; nothing approves field use."""
from __future__ import annotations
import copy, hashlib, io, json, math, re, subprocess, sys, uuid, wave, zipfile
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
CAMPUS = BASE.parent
sys.path.insert(0, str(CAMPUS))
from compile_map import build_graph, alternatives, POI_IDS
import editorial

def now(): return datetime.now(timezone.utc).isoformat()
def digest(data): return hashlib.sha256(data).hexdigest()
def encoded(data): return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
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
    raw = None
    if data[:2] == b'PK':
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            require(len(z.infolist())<=5000 and sum(x.file_size for x in z.infolist())<=200*1024*1024, 'Exportação excessiva.')
            require(len(z.namelist())==len(set(z.namelist())), 'Entradas duplicadas.')
            meta=json.loads(z.read('manifest.json'))
            require(meta.get('format')=='gragoata-portable', 'Use o ZIP portátil do editor, não um pacote do aplicativo.')
            records=json.loads(z.read('records.json')); project=meta['project']
    else:
        raw=json.loads(data.decode('utf-8-sig'))
        if raw.get('type')=='FeatureCollection':
            ext=raw.get('gragoata',{}); project=ext.get('project',{})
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
        segments=[{'id':r['id'], **r['data']} for r in records if r.get('layer_id')=='rotas' and r['data'].get('piso_tatil') is True]
        known={v:k for k,v in POI_IDS.items()}; pois=[]
        for r in records:
            d=r['data']
            # Symbols are the POI records; labels/photos are representations, not POIs.
            is_poi = (r.get('layer_id') in ['poi', 'poi-simbolos'] or
                      'poi_active' in d or 'poi_destination' in d or r['id'] in known)
            if is_poi and r.get('kind') not in ['photo','label'] and d.get('geometry',{}).get('type')=='Point':
                pois.append({'id':known.get(r['id'],r['id']), 'source_id':r['id'], 'name':d.get('display_name') or d.get('name') or r['id'],
                             'coordinates':d['geometry']['coordinates'], 'source_node_id':d.get('navigation_node_id') or d.get('node_id'),
                             'active':d.get('poi_active'), 'destination':d.get('poi_destination'), 'description':d.get('description')})
        snapshot={'project_id':project['id'],'project_name':project.get('name','Mapa'), 'revision':project['revision'],'nodes':nodes,'segments':segments,'pois':pois}
        snapshot['buildings']=[{'id':r['id'],'name':r['data'].get('display_name') or r['data'].get('name'), 'geometry':copy.deepcopy(r['data']['geometry'])} for r in records if r.get('layer_id')=='edificacoes-contornos' and r['data'].get('geometry',{}).get('type') in ['Polygon','MultiPolygon']]
    require(snapshot['segments'] and snapshot['pois'], 'Fonte sem segmentos táteis ou pontos de interesse.')
    for group in ['segments','pois']:
        require(len({x['id'] for x in snapshot[group]})==len(snapshot[group]), 'IDs duplicados: '+group)
    for pt in snapshot['nodes'].values():
        require(len(pt)==2 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in pt) and -180<=pt[0]<=180 and -90<=pt[1]<=90, 'Coordenada inválida.')
    graph,coords,edges,issues=build_graph(snapshot)
    require(edges, 'Nenhum segmento possui conectividade explícita utilizável.')
    return {'filename':Path(filename).name,'sha256':digest(data),'imported_at':now(),'snapshot':snapshot,'issues':issues,'importer_version':2}

def selected_pois(project):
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
    return [{'segment_ids':r['edges'],'distance_m':round(r['cost'],1)} for r in alternatives(g,a,b,alternative_limit(project))]

def add_route(project, origin, destination, ids, title, _edges=None, _library=None):
    path=route_path(project,origin,destination,ids,_edges)
    names={x['id']:x['name'] for x in project['source']['snapshot']['pois']}
    r={'id':uid(),'origin':origin,'destination':destination,'title':title or names[origin]+' → '+names[destination],
       'segment_ids':ids, 'path':path, 'overview':'','farewell':'Até a próxima. Siga Bem!',
       'ready':False,'sections':[{'id':uid(),'title':'Trecho 1','segment_ids':ids[:],'text':'','reviewed':False}],
       'instructions':{sid:{'text':'','reviewed':False} for sid in ids}}
    project['routes'].append(r); editorial.suggest(project,r,shared=_library); return r

def add_all_routes(project, progress=None, library=None):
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
            row={'origin':names[origin],'destination':names[destination],'existing':len(existing),'added':0,'reason':''}
            result['existing']+=len(existing)
            if len(existing)>=limit:
                row['reason']='Quantidade já atendida; trajetos existentes preservados.'
            else:
                try:
                    found=candidates(project,origin,destination,graph)
                    sequences={tuple(r['segment_ids']) for r in existing}
                    for index,c in enumerate(found,1):
                        if len(existing)+row['added']>=limit:break
                        key=tuple(c['segment_ids'])
                        if key in sequences:continue
                        add_route(project,origin,destination,c['segment_ids'],names[origin]+' → '+names[destination]+' · alternativa '+str(index),edges,library)
                        sequences.add(key);row['added']+=1;result['added']+=1
                    if not found:row['reason']='Nenhum caminho conectado entre estes pontos.'
                    elif len(existing)+row['added']<limit:row['reason']='Há menos alternativas conectadas que a quantidade solicitada.'
                except ValueError as e:row['reason']=str(e)
            if not existing and not row['added']:result['unavailable']+=1
            result['details'].append(row)
            if progress:progress(len(result['details']),result['pairs'],row['origin']+' → '+row['destination'])
    project['last_bulk_routes']=result
    return result

def texts(project):
    result=[]
    for r in project['routes']:
        result += [{'id':r['id']+'-overview','text':r['overview'],'label':r['title']+' · descrição'},
                   {'id':r['id']+'-farewell','text':r['farewell'],'label':r['title']+' · despedida'}]
        for sec in r['sections']: result.append({'id':sec['id'],'text':sec['text'],'label':r['title']+' · '+sec['title']})
        for sid in r['segment_ids']: result.append({'id':r['id']+'-'+sid,'text':r['instructions'][sid]['text'],'label':r['title']+' · segmento '+str(next(x['number'] for x in r['path'] if x['id']==sid))})
    return result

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

def validate(p, audio_dir=None, model=None, *, interface_test_without_listening=False):
    errors=[]; warnings=[]
    def err(s): errors.append(s)
    if not p.get('source'): return {'errors':['Importe uma fonte cartográfica.'],'warnings':[]}
    try: check_selection(p,selected_pois(p))
    except ValueError as e: err(str(e))
    unsupported=[x['name'] for x in p['source']['snapshot']['pois'] if x['id'] in selected_pois(p) and x['id'] not in ['A','B','C']]
    if unsupported: err('A seleção local aceita todos os pontos. A exportação para esta versão do SigaBem ainda exige atualização do contrato para: '+', '.join(unsupported)+'.')
    try: voice_settings(p)
    except (ValueError,KeyError,TypeError) as e: err(str(e))
    if not p.get('name','').strip() or not p.get('description','').strip(): err('Preencha nome e descrição do pacote.')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,100}',p.get('package_id','')): err('Identificador do pacote inválido.')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,60}',p.get('version','')): err('Versão inválida.')
    if not p['routes']: err('Crie pelo menos um trajeto.')
    all_ids=[]
    for r in p['routes']:
        label=r['title'] or r['id']; all_ids.append(r['id'])
        try: route_path(p,r['origin'],r['destination'],r['segment_ids'])
        except (ValueError,KeyError) as e: err(label+': '+str(e))
        if r['origin'] not in ['A','B','C'] or r['destination'] not in ['A','B','C']: err(label+': o aplicativo atual aceita apenas pontos A, B e C.')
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
            if audio_dir:
                file=audio_dir/(a['key']+'.wav')
                if not file.is_file() or digest(file.read_bytes())!=a['sha256']: err(t['label']+': integridade do áudio inválida.')
                else:
                    try:
                        with wave.open(str(file),'rb') as wav:
                            require(wav.getnframes()>0 and wav.getnchannels()>0 and wav.getframerate()>0,'WAV vazio.')
                    except (ValueError,wave.Error,EOFError): err(t['label']+': WAV ilegível ou vazio.')
            if not a.get('reviewed'):
                if interface_test_without_listening: warnings.append(t['label']+': escuta pendente; liberação explícita somente para teste da interface.')
                else: err(t['label']+': falta aprovar a escuta.')
    if len(set(all_ids))!=len(all_ids): err('IDs de trajetos/trechos duplicados.')
    warnings += ['Pacote de ensaio: revisão editorial e conectividade não comprovam condições em campo.',
                 'Comprimentos estimados pela geometria; sentidos de circulação não certificados.']
    return {'errors':errors,'warnings':warnings,'editorial_issues':[{'route_id':r['id'],'title':r['title'],'items':editorial.issues(r)} for r in p['routes'] if editorial.issues(r)]}

def make_manifest(p, model):
    s=p['source']['snapshot']; used={x for r in p['routes'] for x in r['segment_ids']}; poi_ids=set(selected_pois(p))
    m={'format':'campus-accessible-navigation','schema_version':2,'package_id':p['package_id'],'package_version':p['version'],
       'campus_id':s['project_id'],'map_name':p['name'],'source_revision':s['revision'],'generated_at':now(),
       'publication_status':'interface_test','map_info':{'location':p['location'],'description':p['description'],'institution':'Universidade Federal Fluminense (UFF)','created_at':now()},
       'source_info':{k:v for k,v in p['source'].items() if k not in ['snapshot','issues']},
       'compatibility':{'app_id':'sigabem','min_app_version':'0.6.0','required_features':['map-info-v1','recorded-audio-v1','voice-info-v1']},
       'voice_info':{**model['voice_info'],'speed':p['voice']['speed'],'total_steps':10},
       'pois':[{**x,'source_flags':{'active':x.get('active'),'destination':x.get('destination')},'active':True,'destination':True} for x in s['pois'] if x['id'] in poi_ids],'segments':[x for x in s['segments'] if x['id'] in used],
       'routes':[],'sections':[],'instructions':[],'audio':[]}
    needed=[]
    for r in p['routes']:
        path=route_path(p,r['origin'],r['destination'],r['segment_ids'])
        out={'id':r['id'],'origin':r['origin'],'destination':r['destination'],'title':r['title'],'overview':r['overview'],
             'overview_audio_id':r['id']+'-overview','status':'draft','eligible':False,'interface_test':r['ready'],
             'distance_m':round(sum(x['length_m'] for x in path),1),'distance_method':'estimated_polyline_between_linked_entrances',
             'estimated_time_minutes':None,'recommendation_reason':None,'conditions':[], 'section_ids':[], 'instruction_ids':[],
             'segment_ids':r['segment_ids'],'segment_numbers':[x['number'] for x in path], 'oriented_path':path}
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
    # The app forbids duplicate audio paths: aliases resolve to one canonical entry.
    aliases={}; canonical={}
    catalog={t['id']:t for t in texts(p)}
    for aid in needed:
        a=p['audio'][aid]; key=a['key']; aliases[aid]=canonical.setdefault(key,aid)
        if aliases[aid]!=aid: continue
        m['audio'].append({'id':aid,'path':'audio/'+key+'.wav','text':catalog[aid]['text'], 'text_hash':digest(catalog[aid]['text'].encode()),
                           'sha256':a['sha256'],'duration_seconds':a['duration_seconds'],'mime_type':'audio/wav','synthesis':a['spec']})
    for it in m['routes']+m['sections']+m['instructions']:
        for k in ['audio_id','overview_audio_id','farewell_audio_id']:
            if k in it: it[k]=aliases[it[k]]
    return m

def export_package(p, root, model, *, test_release_authorization=None):
    if test_release_authorization is not None:
        require(test_release_authorization.get('scope')=='interface_test_without_listening' and bool(test_release_authorization.get('authorized_at')) and bool(test_release_authorization.get('user_statement')), 'Autorização explícita de teste ausente.')
    report=validate(p,root/'audio',model,interface_test_without_listening=test_release_authorization is not None); require(not report['errors'],'\n'.join(report['errors']))
    m=make_manifest(p,model); out=root/'exports'; out.mkdir(exist_ok=True)
    if test_release_authorization is not None:
        m['audio_review']={'status':'listening_pending','release_authorization':test_release_authorization,'unreviewed_text_ids':[t['id'] for t in texts(p) if not p['audio'].get(t['id'],{}).get('reviewed')]}
    name=p['package_id']+'-'+p['version']+'.zip'; target=out/name
    require(not target.exists(),'Esta versão já existe. Escolha outra versão.')
    files={'manifest.json':encoded(m),'MAPA.txt':(p['name']+'\n'+p['location']+'\n\n'+p['description']+'\n\nEnsaio de interface. Rotas não liberadas para caminhada.\n').encode(),
           'VOZ-LICENCA.txt':model['license'].encode(),'modelo-inventario.json':encoded(model['inventory'])}
    for a in m['audio']: files[a['path']]=(root/'audio'/Path(a['path']).name).read_bytes()
    if test_release_authorization is not None:
        files['REVISAO-DE-ESCUTA.json']=encoded(m['audio_review'])
        files['MAPA.txt']+='\nExportação autorizada somente para teste de interface, sem revisão de escuta dos áudios alterados. Não constitui aprovação de escuta nem validação em campo.\n'.encode('utf-8')
    from review_resources import attach
    attach(p,m,files)
    files['manifest.json']=encoded(m)
    files['integridade.json']=encoded({k:digest(v) for k,v in files.items()})
    require(len(files)<=2000 and sum(map(len,files.values()))<=200*1024*1024,'Pacote ultrapassa limites do aplicativo.')
    temp=out/(uid()+'.pending.zip')
    try:
        with zipfile.ZipFile(temp,'x',zipfile.ZIP_DEFLATED) as z:
            for k,v in files.items(): z.writestr(k,v)
        distribution_audio=None
        if temp.stat().st_size>50*1024*1024:
            from distribution_audio import compact
            distribution_audio=compact(m,files)
            attach(p,m,files)
            files['manifest.json']=encoded(m)
            files['integridade.json']=encoded({k:digest(v) for k,v in files.items() if k!='integridade.json'})
            with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
                for k,v in files.items():z.writestr(k,v)
        require(len(files)<=2000 and sum(map(len,files.values()))<=200*1024*1024,'Pacote ultrapassa limites do aplicativo.')
        require(temp.stat().st_size<=50*1024*1024,'ZIP acima de 50 MiB mesmo após compactação dos áudios de distribuição.')
        with zipfile.ZipFile(temp) as z:
            require(z.testzip() is None,'ZIP corrompido.')
            for k,h in json.loads(z.read('integridade.json')).items(): require(digest(z.read(k))==h,'Hash divergente: '+k)
        run=subprocess.run(['node',str(BASE/'validate-app.cjs'),str(temp)],capture_output=True,text=True,encoding='utf-8',timeout=90)
        require(run.returncode==0,'Importador do aplicativo rejeitou o pacote: '+run.stdout+run.stderr)
        evidence=json.loads(run.stdout)
        # Exclusive creation protects historical versions, even with concurrent exports.
        with target.open('xb') as f: f.write(temp.read_bytes())
        result={'filename':name,'sha256':digest(target.read_bytes()),'bytes':target.stat().st_size,'created_at':now(),'validation':report,'app_validation':evidence,'distribution_audio':distribution_audio}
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
