"""Reviewable oriented-route partition. Cuts require real references and preserve close decisions."""
import collections,hashlib,json,math

def fingerprint(route):return hashlib.sha256(json.dumps([(x['id'],x['forward']) for x in route['path']],separators=(',',':')).encode()).hexdigest()
def require(ok,message):
    if not ok:raise ValueError(message)
def preview(project,settings=None):
    cfg={'reuse_level':70,'min_section_m':5,'max_section_m':80,**(settings or {})}
    require(type(cfg['reuse_level']) is int and 0<=cfg['reuse_level']<=100,'Reúso deve ficar entre 0 e 100.')
    require(all(type(cfg[k]) in (float,int) and math.isfinite(cfg[k]) and cfg[k]>0 for k in ('min_section_m','max_section_m')) and cfg['min_section_m']<cfg['max_section_m'],'Limites de comprimento inválidos.')
    require(project.get('source') and bool(project['routes']),'Importe a fonte e prepare trajetos antes da partição.')
    rows=[];frequency=collections.Counter()
    for r in project['routes']:
        require(bool(r['path']),'Trajeto sem caminho orientado.')
        refs=r.get('editorial',{}).get('endpoint_references',{});banned={p[k] for p in r.get('editorial',{}).get('close_decisions',[]) for k in ('first','second')}
        mandatory={i+1 for i,x in enumerate(r['path']) if x['id'] in r.get('editorial',{}).get('mandatory_ends',[])}
        allowed=[0]+[i+1 for i,x in enumerate(r['path']) if i+1 in mandatory or i==len(r['path'])-1 or refs.get(x['id']) and i+1 not in banned]
        tokens=tuple((x['id'],x['forward']) for x in r['path']);seen=set()
        for i,a in enumerate(allowed):
            for b in allowed[i+1:]:seen.add(tokens[a:b])
        frequency.update(seen);rows.append((r,allowed,tokens,mandatory))
    output=[];all_keys=[];shared_segments=0;total_segments=0
    for r,allowed,tokens,mandatory in rows:
        prefix=[0.0]
        for x in r['path']:prefix.append(prefix[-1]+x['length_m'])
        best={0:(0.0,[])};weight=cfg['reuse_level']/100
        for i,b in enumerate(allowed[1:],1):
            options=[]
            for a in allowed[:i]:
                if any(a<m<b for m in mandatory):continue
                length=prefix[b]-prefix[a];count=b-a;freq=frequency[tokens[a:b]]
                penalty=max(0,cfg['min_section_m']-length)/cfg['min_section_m']+max(0,length-cfg['max_section_m'])/cfg['max_section_m']
                cost=.35+penalty+(1-weight)*abs(count-5)/5+weight*(count/len(tokens))/freq
                options.append((best[a][0]+cost,best[a][1]+[(a,b)]))
            best[b]=min(options,key=lambda x:(round(x[0],12),len(x[1]),x[1]))
        sections=[]
        for a,b in best[len(tokens)][1]:
            key=tokens[a:b];length=round(prefix[b]-prefix[a],2);shared=frequency[key]>1;all_keys.append(key);total_segments+=len(key)
            if shared:shared_segments+=len(key)
            sections.append({'segment_ids':[s for s,_ in key],'directions':[d for _,d in key],'length_m':length,'end_reference':r.get('editorial',{}).get('endpoint_references',{}).get(r['path'][b-1]['id']),'shared_route_count':frequency[key],'length_warning':'short' if length<cfg['min_section_m'] else 'long' if length>cfg['max_section_m'] else None})
        output.append({'route_id':r['id'],'title':r['title'],'route_fingerprint':fingerprint(r),'sections':sections})
    payload={'contract_version':'section-partition-v1','status':'preview','source_sha256':project['source']['sha256'],'source_revision':project['source']['snapshot']['revision'],'settings':cfg,'routes':output,'metrics':{'total_sections':len(all_keys),'unique_oriented_sections':len(set(all_keys)),'geometry_reuse_ratio':shared_segments/total_segments if total_segments else 0},'limitations':['Reúso geométrico não garante texto ou áudio idêntico.','Limites de comprimento são metas; referências e decisões próximas têm prioridade.','Aprovar a partição não reescreve roteiros existentes. Gerar novas sugestões arquiva as anteriores.']}
    payload['id']=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:24]
    return payload
def approve(project,plan):
    expected=preview(project,plan.get('settings'))
    require(plan==expected,'Prévia alterada ou desatualizada; gere novamente com os trajetos atuais.')
    require(all(s.get('end_reference') for r in plan['routes'] for s in r['sections']),'Há referências de chegada pendentes; revise a divisão antes de aprovar.')
    project.setdefault('section_partition_history',[])
    if project.get('section_partition'):project['section_partition_history'].append(project['section_partition'])
    project['section_partition']={**expected,'status':'approved'}
def cuts(project,route,reference,banned):
    plan=project.get('section_partition')
    if not plan or plan.get('status')!='approved':return None
    require(plan['source_sha256']==project['source']['sha256'],'Partição pertence a outra fonte; gere uma nova prévia.')
    row=next((r for r in plan['routes'] if r['route_id']==route['id']),None)
    if not row:return None
    require(row['route_fingerprint']==fingerprint(route),'Trajeto mudou após aprovação da partição.')
    flat=[sid for s in row['sections'] for sid in s['segment_ids']]
    require(flat==route['segment_ids'],'Partição não corresponde à sequência atual.')
    result=[];start=0
    for section in row['sections']:
        end=start+len(section['segment_ids'])-1
        require(end==len(route['path'])-1 or (end+1 not in banned or plan.get('workflow_reviewed') is True) and reference(end),'Partição corta decisão próxima ou cria fim sem referência.')
        result.append((start,end));start=end+1
    return result
