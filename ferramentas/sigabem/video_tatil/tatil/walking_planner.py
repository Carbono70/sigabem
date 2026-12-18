"""Local planning adapter. Walking v1 contracts and operational maps are untouched."""
import copy
import uuid
from mission_exchange import encode, decode, digest, require, uid
from .walking import validate_map, make_mission, coordinates


class WalkingPlanner:
    def __init__(self, walking, tactile, bridge):
        self.store, self.tactile, self.bridge = walking, tactile, bridge

    def bases(self):
        with self.store.db() as db:
            own = [decode(b) for b, in db.execute("SELECT body FROM records WHERE kind='planning_base'")]
        with self.tactile.db() as db:
            tactile = self.tactile.items(db, 'base')
        return [dict(id='tactile:'+b['id'], project_id=b['project_id'], project_name=b['project_name'], map_revision=b['map_revision']) for b in tactile] + [self.summary(b) for b in own]

    @staticmethod
    def summary(b):
        return {k:b[k] for k in ('id','project_id','project_name','map_revision')}

    def base(self, key):
        require(isinstance(key,str), 'Selecione uma base do mapa.')
        if key.startswith('tactile:'):
            b=self.tactile.detail('base',key[len('tactile:'):])
            result=dict(self.summary(b),id=key,geojson=copy.deepcopy(b['geojson']))
        else:
            with self.store.db() as db:result=self.store._get(db,'planning_base',key)
            require(result is not None,'Base de Caminhada não encontrada.')
        points=[]
        for f in result['geojson']['features']:
            if f['geometry']['type']=='Point':
                # Map feature identifiers remain opaque; safe stable IDs travel in v1.
                points.append(dict(id='point-'+str(uuid.uuid5(uuid.NAMESPACE_URL,str(f['id']))),label=f['properties'].get('name') or ('Ponto '+str(f['id'])[:80]),coordinates=copy.deepcopy(f['geometry']['coordinates']),feature_id=str(f['id'])))
        return dict(result,points=points)

    def import_base(self,raw):
        require(len(raw)<=32*1024**2,'Base excede 32 MB.')
        obj=decode(raw);validate_map(obj)
        meta=obj.get('gragoata',{});project=meta.get('project',{})
        require(meta.get('coordinate_system')=='EPSG:4326','A base precisa informar EPSG:4326.')
        from mission_exchange import identifier
        identifier(project.get('id'))
        require(isinstance(project.get('name'),str) and 0<len(project['name'])<=200,'Nome de projeto inválido.')
        require(type(project.get('revision')) is int and project['revision']>=0,'Revisão do mapa ausente.')
        features=[];seen=set()
        for f in obj['features']:
            ident=f.get('id');require(isinstance(ident,str) and 0<len(ident)<=512 and ident not in seen,'Feição sem identidade estável ou repetida.');seen.add(ident)
            props={k:copy.deepcopy(v) for k,v in f['properties'].items() if k in ('name','type','number','piso_tatil','rua','building','level')}
            label=f['properties'].get('display_name') or f['properties'].get('name') or f['properties'].get('label')
            if label is not None:
                require(isinstance(label,str) and 0<len(label.strip())<=200,'Nome de ponto/contexto inválido ou excessivo.')
                props['name']=label
            features.append(dict(type='Feature',id=ident,geometry=copy.deepcopy(f['geometry']),properties=props))
        geo=dict(type='FeatureCollection',features=features)
        key='walking-base-'+digest(encode(dict(project=project,geojson=geo)))
        base=dict(id=key,project_id=project['id'],project_name=project['name'],map_revision=project['revision'],geojson=geo)
        with self.store.lock,self.store.db() as db:
            if self.store._get(db,'planning_base',key) is None:self.store._put(db,'planning_base',key,base)
        return self.base(key)

    def prepare(self,req):
        require(isinstance(req,dict),'Pedido inválido.')
        base=self.base(req.get('base_id'));points={p['id']:p for p in base['points']}
        manual=req.get('manual_points',[])
        require(isinstance(manual,list) and len(manual)<=100,'Use até 100 pontos manuais.')
        for p in manual:
            require(isinstance(p,dict) and isinstance(p.get('id'),str) and p['id'].startswith('manual-') and p['id'] not in points,'Identidade de ponto manual inválida ou repetida.')
            coordinates(p.get('coordinates'))
            points[p['id']]=dict(id=p['id'],label=p.get('label'),coordinates=p['coordinates'])
        def point(key):
            require(isinstance(key,str) and key in points,'Selecione um ponto cadastrado ou manual da base atual.')
            return copy.deepcopy(points[key])
        ways=req.get('waypoints',[])
        require(isinstance(ways,list) and len(ways)<=100 and all(isinstance(k,str) for k in ways) and len(set(ways))==len(ways),'Passagens repetidas ou inválidas.')
        plan=dict(start=point(req.get('start')),end=point(req.get('end')),waypoints=[point(k) for k in ways],suggested_path=copy.deepcopy(req.get('suggested_path')),direction=req.get('direction','unspecified'))
        operator=copy.deepcopy(req.get('operator'))
        require(isinstance(operator,dict),'Informe o destinatário.')
        if not operator.get('id'):operator['id']=uid()
        data=dict(id=req.get('id'),title=req.get('title'),instructions=req.get('instructions',''),operator=operator,planned=plan,submode=req.get('submode'),return_contact=copy.deepcopy(req.get('return_contact',{})))
        return base,data

    def preview(self,req):
        base,data=self.prepare(req)
        return dict(mission=make_mission(data,base['project_id'],base['map_revision']),base=self.summary(base))

    def create(self,req):
        require(isinstance(req,dict) and isinstance(req.get('id'),str) and bool(req['id']),'Confira a prévia para obter a identidade da missão antes de salvar.')
        base,data=self.prepare(req)
        with self.store.lock,self.store.db() as db:
            old=self.store._get(db,'mission',data['id']) if data.get('id') else None
            if old:
                data['created_at']=old['created_at']
                if not req.get('operator',{}).get('id'):data['operator']['id']=old['operator']['id']
            mission=make_mission(data,base['project_id'],base['map_revision'])
            require(old is None or old==mission,'ID de missão já existe com outro conteúdo. Prepare uma nova missão.')
            link=dict(base_id=base['id'],base_hash=digest(encode(base['geojson'])))
            key='plan-for-'+mission['id'];previous=self.store._get(db,'mission_plan',key)
            require(previous is None or previous==link,'A missão está vinculada a outra base; não será reatribuída.')
            require(db.execute('SELECT kind FROM records WHERE id=?',(mission['id'],)).fetchone() in (None,('mission',)),'Identidade já utilizada por outro registro.')
            if old is None:self.store._put(db,'mission',mission['id'],mission)
            if previous is None:self.store._put(db,'mission_plan',key,link)
        return dict(mission=mission)

    def missions(self):
        with self.store.db() as db:links={key[len('plan-for-'):]:decode(body) for key,body in db.execute("SELECT id,body FROM records WHERE kind='mission_plan'")}
        return [dict(m,planning_base_id=links.get(m['id'],{}).get('base_id')) for m in self.store.list_missions()]

    def export(self,req):
        ids=req.get('mission_ids')
        require(isinstance(ids,list) and 0<len(ids)<=1000 and all(isinstance(k,str) for k in ids) and len(set(ids))==len(ids),'Selecione missões distintas de Caminhada.')
        with self.store.lock,self.store.db() as db:
            links=[self.store._get(db,'mission_plan','plan-for-'+key) for key in ids]
        require(all(links),'Missão sem base de emissão confirmada. Faça a incorporação assistida; não será usada uma base atual por suposição.')
        require(len({p['base_id'] for p in links})==1,'Selecione missões da mesma base e revisão.')
        base=self.base(links[0]['base_id'])
        require(all(p['base_hash']==digest(encode(base['geojson'])) for p in links),'A base arquivada diverge da emissão.')
        return self.store.export_bundle(ids,base['geojson'],req.get('title') or 'Missões de Caminhada')
