"""Project registry and immutable preparation/component versions; old files stay put."""
import copy,json,re
from pathlib import Path
import core,project_model as pm

COMPONENTS={
 'source':('source','map_information_import','map_media_selection'),
 'selection':('locality_configuration','selected_locality_ids','internal_locality_texts'),
 'routes':('routes','alternatives_per_pair'),
 'sections':('section_partition',),
 'scripts':('navigation_texts','guidance_events'),
 'rules':('editorial_profile','guidance_configuration','preparation_rules','alternatives_per_pair','preferred_partition_settings'),
 'voice':('voice','distribution_audio_quality','audio_reuse'),'audio':('audio','audio_clips')}
_PREPARATION_CACHE={}
LABELS={'source':'Fonte e apresentação','selection':'Localidades e acessos','routes':'Trajetos','sections':'Trechos','scripts':'Roteiros e textos associados','rules':'Regras e preferências','voice':'Voz e pronúncias','audio':'Gravações'}

class Library:
    def __init__(self,root):self.root=root;self.file=root/'preparation-workspace.json'
    def read(self):
        if self.file.exists():return json.loads(self.file.read_text(encoding='utf-8'))
        return {'schema_version':1,'revision':0,'projects':[{'id':'gragoata-uff','name':'Gragoatá - UFF','location':'Campus do Gragoatá, Niterói — RJ'}],'bindings':{},'versions':[],'profiles':[]}
    def write(self,c):c['revision']+=1;core.save_json(self.file,c);return c
    def register(self,p,project_id='gragoata-uff'):
        c=self.read();core.require(any(x['id']==project_id for x in c['projects']),'Projeto inexistente.')
        c['bindings'][p['id']]={'project_id':project_id,'archived':False};self.write(c)
    def list(self):
        c=self.read();rows=[]
        for file in (self.root/'projects').glob('*.json'):
            stat=file.stat();key=(stat.st_mtime_ns,stat.st_size,stat.st_ino);cached=_PREPARATION_CACHE.get(str(file))
            if cached and cached[0]==key:row=copy.deepcopy(cached[1])
            else:
                p=json.loads(file.read_text(encoding='utf-8'));row={'id':p['id'],'revision':p['revision'],'name':p.get('preparation',{}).get('modules',{}).get('visual',{}).get('data',{}).get('preparation_label') or p['name'],'legacy':not pm.structured(p),'source_revision':(p.get('source') or {}).get('snapshot',{}).get('revision'),'type':'visual'};_PREPARATION_CACHE[str(file)]=(key,copy.deepcopy(row))
            b=c['bindings'].get(row['id'],{'project_id':'gragoata-uff','archived':row['legacy']});rows.append({**row,'project_id':b['project_id'],'archived':b['archived']})
        return {**c,'preparations':rows}
    def project(self,name,location):
        core.require(isinstance(name,str) and name.strip() and len(name)<=200,'Informe o nome do projeto.')
        c=self.read();item={'id':core.uid(),'name':name.strip(),'location':location.strip()[:500]};c['projects'].append(item);self.write(c);return item
    def initialize(self):
        c=self.read()
        for row in self.list()['preparations']:c['bindings'].setdefault(row['id'],{'project_id':row['project_id'],'archived':row['archived']})
        return self.write(c)
    def update_project(self,identifier,name,location):
        core.require(isinstance(name,str) and bool(name.strip()) and len(name)<=200,'Informe o nome do projeto.')
        c=self.read();row=next((r for r in c['projects'] if r['id']==identifier),None);core.require(row is not None,'Projeto inexistente.');row.update(name=name.strip(),location=location.strip()[:500]);self.write(c);return row
    def archive(self,pid,archived):
        c=self.read();core.require((self.root/'projects'/(pid+'.json')).is_file(),'Pacote em elaboração inexistente.')
        b=c['bindings'].setdefault(pid,{'project_id':'gragoata-uff'});b['archived']=bool(archived);self.write(c)
    def checkpoint(self,p,label='',kind='version'):
        raw=core.encoded(p);sha=core.digest(raw);folder=self.root/'preparation-versions';folder.mkdir(exist_ok=True);file=folder/(sha+'.json')
        if not file.exists():file.write_bytes(raw)
        c=self.read();binding=c['bindings'].get(p['id'],{'project_id':'gragoata-uff'});existing=next((v for v in c['versions'] if v['sha256']==sha),None)
        if existing:return existing
        components={}
        for name,keys in COMPONENTS.items():
            value={k:copy.deepcopy(p[k]) for k in keys if k in p};h=core.digest(core.encoded(value));f=folder/(h+'.component.json')
            if not f.exists():f.write_bytes(core.encoded(value))
            components[name]=h
        row={'id':sha,'sha256':sha,'preparation_id':p['id'],'preparation_revision':p['revision'],'project_id':binding['project_id'],'label':label.strip()[:200] or p.get('preparation_label') or p['name'],'kind':kind,'created_at':core.now(),'source_revision':(p.get('source') or {}).get('snapshot',{}).get('revision'),'source_sha256':(p.get('source') or {}).get('sha256'),'components':components}
        c['versions'].append(row);self.write(c);return row
    def version(self,identifier):
        c=self.read();row=next((v for v in c['versions'] if v['id']==identifier),None);core.require(row is not None,'Versão inexistente.')
        raw=(self.root/'preparation-versions'/(row['sha256']+'.json')).read_bytes();core.require(core.digest(raw)==row['sha256'],'A versão arquivada foi alterada.')
        return pm.materialize(json.loads(raw))
    def profile(self,p,label):
        core.require(isinstance(label,str) and bool(label.strip()),'Dê um nome ao perfil.')
        c=self.read();fields=('editorial_profile','guidance_configuration','voice','alternatives_per_pair','preparation_rules','distribution_audio_quality','audio_reuse')
        row={'id':core.uid(),'label':label.strip()[:200],'project_id':c['bindings'].get(p['id'],{}).get('project_id','gragoata-uff'),'created_at':core.now(),'data':{k:copy.deepcopy(p[k]) for k in fields if k in p}}
        import editorial,guidance_transitions
        row['data'].update(editorial_profile=copy.deepcopy(editorial.profile(p)),guidance_configuration=copy.deepcopy(guidance_transitions.settings(p)),voice=copy.deepcopy(core.voice_settings(p)),alternatives_per_pair=core.alternative_limit(p),preparation_rules=copy.deepcopy(p.get('preparation_rules',[])))
        row['generator_version']=editorial.VERSION
        partition=p.get('preferred_partition_settings') or p.get('section_partition',{}).get('settings') or {'reuse_level':70,'min_section_m':5,'max_section_m':80}
        if partition:row['data']['preferred_partition_settings']=copy.deepcopy(partition)
        c['profiles'].append(row);self.write(c);return row
    def fresh(self,project_id,label='',profile_id=None):
        p=pm.create(core.new_project());p['preparation_label']=label.strip()[:200] or 'Pacote de apoio à pessoa com deficiência visual'
        p.update(distribution_audio_quality='A3',audio_reuse='sentences-v1')
        if profile_id:
            profile=next((r for r in self.read()['profiles'] if r['id']==profile_id and r['project_id']==project_id),None);core.require(profile is not None,'Perfil não pertence a este projeto.');p.update(copy.deepcopy(profile['data']))
        return p
    def fork(self,donor,label=''):
        p=pm.create(copy.deepcopy(donor));old=p['id'];p.update(id=core.uid(),revision=0,created_at=core.now(),package_id=donor['package_id'][:70]+'-'+core.uid(),preparation_label=label.strip()[:200] or 'Cópia de '+donor.get('preparation_label',donor['name']))
        p['preparation']['origin']={'preparation_id':old,'revision':donor['revision'],'copied_at':core.now()}
        workflow=p['visual_workflow'];release=workflow.get('approvals',{}).pop('release',None)
        if release:workflow.setdefault('history',[]).append({'step':'release','previous':release,'reason':'new_preparation_requires_release_review'})
        return p

def compare(target,donor):
    a=target.get('source');b=donor.get('source');same=bool(a and b and a['sha256']==b['sha256']);results={}
    def row(name,status,message,**extra):results[name]={'label':LABELS[name],'status':status,'message':message,**extra}
    row('source','same' if same else 'untested','Mesma fonte arquivada.' if same else 'Trocar a fonte exige um novo pacote em elaboração ou uma pacote em elaboração sem trajetos.')
    chosen=donor.get('selected_locality_ids',[]);available={l['id'] for l in (target.get('locality_configuration') or {}).get('localities',[])};missing=[id for id in chosen if id not in available]
    row('selection','same' if same else 'compatible' if a and not missing else 'partial' if a and len(missing)<len(chosen) else 'incompatible','IDs conferidos no catálogo atual.' if not missing else 'Há localidades ausentes na fonte atual.',missing=missing)
    sa=(a or {}).get('snapshot',{});sb=(b or {}).get('snapshot',{});paths={s['id']:s for s in sa.get('segments',[])};old={s['id']:s for s in sb.get('segments',[])};pois={x['id']:x for x in sa.get('pois',[])};opois={x['id']:x for x in sb.get('pois',[])}
    changed=[]
    for r in donor.get('routes',[]):
        if any(paths.get(id)!=old.get(id) or id not in paths for id in r['segment_ids']) or any(pois.get(r[k])!=opois.get(r[k]) or r[k] not in pois for k in ('origin','destination')):changed.append(r['id'])
    # Physical locality/service changes must not be hidden behind unchanged geometry.
    def nav(p):
        c=copy.deepcopy(p.get('locality_configuration',{}))
        for l in c.get('localities',[]):l.pop('native_revision',None)
        return c
    nav_same=nav(target)==nav(donor)
    safe=bool(a and b and not changed and nav_same)
    def context(p):return [r for r in (p.get('source') or {}).get('snapshot',{}).get('locality_context',{}).get('records',[]) if r.get('data',{}).get('type') not in ('map_metadata','media_repository','media_category')]
    for name in ('routes','sections','scripts'):
        safe_component=safe and (name=='routes' or context(target)==context(donor))
        row(name,'same' if same and nav_same else 'compatible' if safe_component else 'incompatible','Dependências da fonte e dos acessos conferidas.' if safe_component else 'Trajetos, acessos ou referências mudaram; gere e revise novamente.',affected_routes=changed)
    row('rules','compatible','Preferências reutilizáveis, sem copiar revisões físicas ou textos vinculados ao mapa.')
    row('voice','compatible','Configuração reutilizável; gravações serão conferidas contra texto, voz, ritmo e pronúncias.')
    row('audio','untested','A gravação só será aproveitada se a especificação atual e o SHA256 do arquivo coincidirem.')
    return results

def apply_components(target,donor,components,root,*,allow_partial=False):
    import locality_selection,voice
    core.require(isinstance(components,list) and set(components)<=set(COMPONENTS)-{'source'},'Selecione componentes válidos. A fonte é escolhida na etapa03.')
    report=compare(target,donor);p=copy.deepcopy(target)
    core.require(not p.get('routes') or not set(components)&{'selection','routes','sections','scripts'},'Para substituir componentes com trajetos existentes, crie uma cópia na etapa02; o original fica preservado.')
    for name in ('selection','routes','sections','scripts','rules','voice'):
        if name not in components:continue
        if name=='audio':continue
        state=report[name]['status'];core.require(state not in ('incompatible','untested'),'Componente incompatível: '+LABELS[name])
        core.require(state!='partial' or allow_partial,'Confirme o uso somente das localidades compatíveis.')
        if name=='selection':
            ids=[id for id in donor.get('selected_locality_ids',[]) if id not in report[name].get('missing',[])];locality_selection.apply(p,ids)
            if 'internal_locality_texts' in donor:p['internal_locality_texts']=copy.deepcopy(donor['internal_locality_texts'])
        else:
            if name in ('sections','scripts'):
                routes={r['id']:r for r in p['routes']};donor_routes={r['id']:r for r in donor['routes']}
                core.require(bool(routes) and set(routes)<=set(donor_routes),'Reutilize primeiro os trajetos correspondentes para copiar trechos ou roteiros.')
                for id,r in routes.items():
                    original=donor_routes[id]
                    core.require(r['segment_ids']==original['segment_ids'],'O trajeto não corresponde à versão dos textos.')
                    keys=('sections','section_roles') if name=='sections' else ('sections','instructions','overview','farewell','editorial','ready')
                    for key in keys:
                        if key in original:r[key]=copy.deepcopy(original[key])
            for key in COMPONENTS[name]:
                if key in donor:p[key]=copy.deepcopy(donor[key])
    if 'sections' in components or 'scripts' in components:
        plan=p.get('section_partition')
        if plan and report['sections']['status'] in ('same','compatible'):
            plan['source_sha256']=p['source']['sha256'];plan['source_revision']=p['source']['snapshot']['revision'];plan['reused_from_source']=donor['source']['sha256']
        for r in p['routes']:
            if r.get('workflow_partition_refs'):r['workflow_partition_refs']['source_sha256']=p['source']['sha256']
        if 'scripts' in components:p.setdefault('visual_workflow',{})['scripts_generated_at']=core.now()
    if 'routes' in components and 'scripts' not in components:
        for r in p['routes']:
            r['ready']=False;r['instructions']={id:{'text':'','reviewed':False} for id in r['segment_ids']};r.pop('editorial',None)
            if 'sections' not in components:r['sections']=[]
            else:
                for section in r['sections']:section['text']='';section['reviewed']=False
    if p.get('locality_configuration'):
        if 'selected_locality_ids' not in p:p['selected_locality_ids']=locality_selection.selected(p)
        locality_selection.validate(p,p['selected_locality_ids'])
    if 'rules' in components:
        p['editorial_profile_revision']=target.get('editorial_profile_revision',0)+1;p['route_preferences_revision']=target.get('route_preferences_revision',0)+1
        import preparation_rules,editorial,guidance_transitions
        preparation_rules.validate(p.get('preparation_rules',[]));editorial.profile(p);guidance_transitions.settings(p)
    if 'voice' in components:core.voice_settings(p)
    reused=0
    if 'audio' in components:
        import audio_reuse
        model=voice.model_info();by_spec={core.digest(core.encoded(a['spec'])):a for a in donor.get('audio',{}).values() if a.get('spec') and re.fullmatch('[a-f0-9]{64}',str(a.get('key',''))) and re.fullmatch('[a-f0-9]{64}',str(a.get('sha256','')))}
        verified_clips={}
        for text in core.texts(p):
            spec=core.audio_spec(p,text['text'],model);audio=by_spec.get(core.digest(core.encoded(spec)))
            if not audio:continue
            if audio.get('reuse_contract'):
                if not audio_reuse.enabled(p):continue
                candidate={**p,'audio_clips':donor.get('audio_clips',{})}
                try:audio_reuse.validate_record(candidate,audio,text['text'],root/'audio',model,verified_clips)
                except (ValueError,KeyError,OSError):continue
                p.setdefault('audio_clips',{}).update({part['key']:copy.deepcopy(candidate['audio_clips'][part['key']]) for part in audio['parts']})
                record=copy.deepcopy(audio);prior=p.get('audio',{}).get(text['id'])
                record['reviewed']=bool(prior and prior.get('reviewed') and prior.get('sha256')==record['sha256'] and prior.get('spec')==record['spec'])
                p.setdefault('audio',{})[text['id']]=record;reused+=1;continue
            if audio_reuse.enabled(p):continue
            file=root/'audio'/(audio['key']+'.wav')
            if file.is_file() and core.digest(file.read_bytes())==audio['sha256']:p.setdefault('audio',{})[text['id']]=copy.deepcopy(audio);reused+=1
    p.setdefault('reuse_history',[]).append({'at':core.now(),'from_preparation':donor['id'],'components':components,'compatibility':report,'audio_reused':reused})
    return p
