"""Independent segment missions, immutable bundles and atomic offline imports."""
import copy
import io
from pathlib import Path
from PIL import Image
from mission_exchange import require, uid, now, encode, decode, digest, pack, unpack, identifier, timestamp
from .collection import collection, return_contact
from .locators import locator


class PackageStore:
    def save_batch(self, req):
        require(not req.get('id'), 'Edite uma missão existente individualmente.')
        require(req.get('traversal_mode','single')=='single','Crie uma sequência com save_mission, preservando a ordem.')
        ids=req.get('segment_ids')
        require(isinstance(ids,list) and 0<len(ids)<=1000 and all(isinstance(k,str) for k in ids) and len(set(ids))==len(ids), 'Selecione de 1 a 1.000 segmentos diferentes.')
        with self.lock,self.db() as db:
            base=self.get(db,req.get('base_id'),'base');available={s['id']:s for s in base['segments']}
            require(all(k in available and available[k]['attributes'].get('piso_tatil') is True for k in ids), 'A criação em lote aceita somente segmentos com piso tátil confirmado no Mapa.')
            operator=copy.deepcopy(req.get('operator',{}));operator.setdefault('id',uid())
            batch_id=uid();missions=[]
            for sid in ids:
                item={**req,'operator':operator,'segment_ids':[sid],'contexts':{sid:req.get('contexts',{}).get(sid,{})},'module_version':req.get('module_version',2),'batch_id':batch_id}
                missions.append(self.save_mission(item,_db=db,_base=base))
        return dict(batch_id=batch_id,missions=missions)

    def guide(self, key, mode, step_index=0):
        require(mode in ('overview','detail'), 'Mapa de localização inválido.')
        m=self.detail('mission',key);require((len(m['segments'])==1 or m.get('module_version')==3) and type(step_index) is int and 0<=step_index<len(m['segments']),'Selecione uma etapa válida para ver o mapa.')
        base=self.detail('base',m['base_id']);s=m['segments'][step_index]
        _,images=locator(base,s,m['contexts'][s['id']]['direction'],self.root/'guides')
        return images[mode]

    def export_bundle(self, ids, title='Pacote de missões'):
        require(isinstance(ids,list) and 0<len(ids)<=1000 and all(isinstance(k,str) for k in ids) and len(set(ids))==len(ids), 'Selecione missões diferentes para o pacote.')
        with self.lock,self.db() as db:
            missions=[self.get(db,k,'mission') for k in ids]
            versions={m.get('module_version',1) for m in missions}
            require(len(versions)==1 and versions<={2,3}, 'Exporte pacotes homogêneos de versão 2 ou 3; legados separadamente.')
            version=next(iter(versions))
            require(len({m['base_id'] for m in missions})==1, 'Um pacote usa uma única revisão da base do Mapa.')
            require(len({m['operator']['id'] for m in missions})==1, 'Selecione missões destinadas ao mesmo agente.')
            fingerprints={m['id']:m['revision'] for m in missions}
            for previous in self.items(db,'bundle'):
                if previous['mission_revisions']==fingerprints:
                    return self.bundle_bytes(previous['id'])
            base=self.get(db,missions[0]['base_id'],'base');key=uid();created=now()
            require(isinstance(title,str) and 0<len(title.strip())<=160,'Título do pacote inválido.')
            descriptor=dict(id=key,project_id=base['project_id'],title=title.strip(),created_at=created,mission_ids=ids,mission_revisions=fingerprints,revision=1)
            files={'bundle.json':encode(descriptor),'base.json':encode(base),'map.geojson':encode(base['geojson'])}
            for m in missions:
                if m['status']=='draft': m.update(status='issued',issued_at=created,package_id=key)
                locations=[]
                for i,s in enumerate(m['segments']):
                    meta,images=locator(base,s,m['contexts'][s['id']]['direction'],self.root/'guides')
                    if version==3:
                        from .mission_modes import guide_name
                        meta.update(step_index=i,segment_id=s['id']);meta.update({mode+'_file':guide_name(m,i,mode) for mode in images})
                    else:meta.update({mode+'_file':'guides/'+m['id']+'-'+mode+'.png' for mode in images})
                    locations.append(meta)
                    for mode,path in images.items():files[meta[mode+'_file']]=path.read_bytes()
                m['locator']=copy.deepcopy(locations[0])
                if version==3:m['locators']=locations
            files['missions.json']=encode(missions)
            raw=pack(base['project_id'],'missions','tactile',files,key,created,module_version=version)
            # Validate using the same importer as received local/repository bundles.
            self._bundle_plan(db,raw,allow_drafts=True)
            record={**descriptor,'sha256':digest(raw),'bytes':len(raw),'status':'issued'}
            self._cache_bundle(key,raw)
            for m in missions:self.put(db,'mission',m)
            self.put(db,'bundle',record)
            return raw

    def _cache_bundle(self,key,raw):
        identifier(key);folder=self.root/'packages';folder.mkdir(exist_ok=True)
        target=folder/(digest(key.encode())+'.zip')
        if target.exists():require(target.read_bytes()==raw,'Pacote local com identidade conflitante.')
        else:
            temp=folder/(uid()+'.part');temp.write_bytes(raw);temp.replace(target)

    def bundle_bytes(self,key):
        item=self.detail('bundle',key);raw=(self.root/'packages'/(digest(key.encode())+'.zip')).read_bytes()
        require(digest(raw)==item['sha256'],'Pacote local danificado.');return raw

    def _bundle_plan(self,db,source,allow_drafts=False):
        from .missions import geometry, text
        manifest,files=unpack(source)
        require(manifest['module_id']=='tactile' and manifest['kind']=='missions' and manifest['module_version'] in (2,3), 'A importação de pacotes usa o módulo tátil versão 2 ou 3. Legados existentes continuam disponíveis.')
        version=manifest['module_version']
        required={'bundle.json','base.json','map.geojson','missions.json'}
        require(required<=set(files),'Pacote sem mapa, base ou índice de missões.')
        require(all(len(files[n])<=32*1024**2 for n in required),'Índice ou base excede o limite de tamanho.')
        b,base,missions=decode(files['bundle.json']),decode(files['base.json']),decode(files['missions.json'])
        require(isinstance(b,dict) and isinstance(base,dict) and isinstance(missions,list) and 0<len(missions)<=1000,'Estrutura de pacote inválida.')
        identifier(base.get('id'));identifier(b.get('id'));text(b.get('title'),160,True);text(base.get('project_name'),200,True)
        timestamp(base.get('imported_at'));timestamp(b.get('created_at'))
        require(b['id']==manifest['package_id'] and b.get('created_at')==manifest['created_at'] and b.get('revision')==1 and base.get('project_id')==b.get('project_id')==manifest['project_id'],'Identificação do pacote ou projeto divergente.')
        require(type(base.get('map_revision')) is int and base['map_revision']>=0,'Revisão da base inválida.')
        geo=base.get('geojson');require(isinstance(geo,dict) and geo.get('type')=='FeatureCollection' and decode(files['map.geojson'])==geo,'Mapas divergentes no pacote.')
        require(isinstance(geo.get('features'),list) and len(geo['features'])<=50000,'Mapa inválido.')
        features={}
        for f in geo['features']:
            require(isinstance(f,dict) and f.get('type')=='Feature' and isinstance(f.get('properties'),dict),'Feição inválida.')
            sid=text(f.get('id'),512,True);require(sid not in features,'Feição repetida.');geometry(f.get('geometry'));features[sid]=f
        segments=base.get('segments');require(isinstance(segments,list) and 0<len(segments)<=50000,'Segmentos da base inválidos.')
        available={}
        for s in segments:
            require(isinstance(s,dict),'Segmento inválido.');sid=text(s.get('id'),512,True);geometry(s.get('geometry'))
            require(s['geometry']['type']=='LineString' and sid not in available and sid in features and features[sid]['geometry']==s['geometry'],'Segmento sem geometria coerente com o mapa.')
            require(type(s.get('rev')) is int and s['rev']>0 and isinstance(s.get('attributes'),dict),'Revisão ou atributos do segmento inválidos.');text(s.get('number'),200)
            available[sid]=s
        require(b['id']!=base['id'],'IDs de pacote e base devem ser diferentes.')
        seen=set();duplicates=0
        for m in missions:
            require(isinstance(m,dict),'Missão inválida.');identifier(m.get('id'));require(m['id'] not in seen|{b['id'],base['id']},'Identificador repetido no pacote.');seen.add(m['id'])
            require(m.get('project_id')==base['project_id'] and m.get('base_id')==base['id'] and m.get('map_revision')==base['map_revision'] and m.get('module_version')==version and m.get('status')=='issued','Missão incompatível com a base ou versão.')
            require(type(m.get('revision')) is int and m['revision']>0,'Revisão de missão inválida.')
            for k in ('created_at','updated_at','issued_at'):timestamp(m.get(k))
            for k,n in [('title',160),('campaign',120),('instructions',6000)]:text(m.get(k),n,k=='title')
            op=m.get('operator');require(isinstance(op,dict),'Agente inválido.');identifier(op.get('id'));text(op.get('name'),100,True)
            segs=m.get('segments');require(isinstance(segs,list) and (len(segs)==1 if version==2 else 1<=len(segs)<=100) and all(isinstance(s,dict) for s in segs),'Quantidade de segmentos inválida para o perfil.')
            ids=[s.get('id') for s in segs];require(all(isinstance(sid,str) for sid in ids) and len(set(ids))==len(ids),'Segmentos repetidos ou inválidos.')
            c=m.get('contexts');require(isinstance(c,dict) and set(c)==set(ids),'Contexto da missão inválido.')
            for s in segs:
                sid=s['id'];require(available.get(sid)==s,'Segmento diverge da base.')
                require(isinstance(c[sid],dict) and c[sid].get('direction') in ('A-B','B-A'),'Contexto da missão inválido.')
                for k in ('start_description','end_description','context'):text(c[sid].get(k),1000)
            require(collection(m.get('collection'))==m.get('collection') and return_contact(m.get('return_contact'))==m.get('return_contact'),'Opções de coleta incompletas.')
            from .mission_rules import CHECKS, number, PROFILE_VERSION
            checks=m.get('checks');require(isinstance(checks,list) and checks and all(isinstance(v,str) for v in checks) and len(set(checks))==len(checks) and set(checks)<={x['id'] for x in CHECKS},'Verificações inválidas.')
            require(m.get('tile_cm') is None or number(m['tile_cm'],5,100),'Dimensão de placa inválida.')
            profile=m.get('profile');require(isinstance(profile,dict) and m.get('profile_version')==PROFILE_VERSION,'Perfil de verificações não suportado.')
            require(profile.get('checks')==[x for x in CHECKS if x['id'] in checks] and isinstance(profile.get('answers'),dict) and isinstance(profile.get('required_media'),list),'Perfil de verificações divergente.')
            require(all(k in m['collection']['media'] for k in profile['required_media']),'Mídia solicitada inválida.')
            if version==3:
                from .mission_modes import validate_mission,guide_name
                validate_mission(m);locs=m.get('locators')
                require(isinstance(locs,list) and len(locs)==len(segs) and m.get('locator')==locs[0],'Localizadores de etapas ausentes ou âncora divergente.')
            else:locs=[m.get('locator')]
            for i,(s,loc) in enumerate(zip(segs,locs)):
                sid=s['id'];coords=s['geometry']['coordinates'];start,end=(coords[0],coords[-1]) if c[sid]['direction']=='A-B' else (coords[-1],coords[0])
                require(isinstance(loc,dict) and loc.get('coordinate_system')=='EPSG:4326' and loc.get('a')==coords[0] and loc.get('b')==coords[-1] and loc.get('start')==start and loc.get('end')==end and loc.get('direction')==c[sid]['direction'] and loc.get('gps_required') is False,'Localização ou sentido do segmento divergente.')
                require(loc.get('bounds')==[min(p[0] for p in coords),min(p[1] for p in coords),max(p[0] for p in coords),max(p[1] for p in coords)],'Limites geográficos divergentes.')
                if version==3:require(loc.get('step_index')==i and loc.get('segment_id')==sid,'Localizador vinculado a outra etapa.')
                for mode in ('overview','detail'):
                    name=guide_name(m,i,mode) if version==3 else 'guides/'+m['id']+'-'+mode+'.png'
                    require(loc.get(mode+'_file')==name and name in files,'Imagem de localização ausente.')
                    require(len(files[name])<=4*1024**2,'Imagem de localização excede o limite.')
                    with Image.open(io.BytesIO(files[name])) as image:
                        require(image.format=='PNG' and image.width*image.height<=2_000_000,'Imagem de localização inválida.');image.verify()
                    required.add(name)
            row=db.execute('SELECT kind,body FROM objects WHERE id=?',(m['id'],)).fetchone()
            if row:
                old=decode(row[1]);valid_draft=allow_drafts and row[0]=='mission' and old['status']=='draft' and old['revision']==m['revision']
                require(row[0]=='mission' and (old==m or valid_draft),'ID de missão já existe com outro conteúdo.');duplicates+=1
        require(set(b.get('mission_ids',[]))==seen and len(b['mission_ids'])==len(seen) and b.get('mission_revisions')=={m['id']:m['revision'] for m in missions},'Índice de missões divergente.')
        require(len({m['operator']['id'] for m in missions})==1,'Pacote mistura destinatários.')
        require(required==set(files),'Pacote contém arquivos sem vínculo.')
        row=db.execute('SELECT kind,body FROM objects WHERE id=?',(base['id'],)).fetchone()
        require(not row or row[0]=='base' and {k:v for k,v in decode(row[1]).items() if k!='imported_at'}=={k:v for k,v in base.items() if k!='imported_at'},'ID de base já existe com outro conteúdo.')
        raw=source.read_bytes() if isinstance(source,Path) else source
        row=db.execute('SELECT kind,body FROM objects WHERE id=?',(b['id'],)).fetchone()
        require(not row or row[0]=='bundle' and decode(row[1])['sha256']==digest(raw),'ID de pacote já existe com outro conteúdo.')
        return b,base,missions,duplicates,raw

    def import_bundle(self,source,preview=True):
        with self.lock,self.db() as db:
            b,base,missions,duplicates,raw=self._bundle_plan(db,source)
            result=dict(package_id=b['id'],project_id=b['project_id'],title=b['title'],new=len(missions)-duplicates,duplicates=duplicates,mission_count=len(missions),operator=missions[0]['operator'],segments=[s['number'] for m in missions for s in m['segments']])
            if preview:return result
            self._cache_bundle(b['id'],raw)
            if not db.execute('SELECT 1 FROM objects WHERE id=?',(base['id'],)).fetchone():self.put(db,'base',base)
            for m in missions:self.put(db,'mission',m)
            self.put(db,'bundle',{**b,'sha256':digest(raw),'bytes':len(raw),'status':'issued'})
            return result
