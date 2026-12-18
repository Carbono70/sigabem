"""Conservative, local proposal engine. Never writes to the canonical map.

Explicit graph nodes only; metric calculations in UTM. The entire imported graph
participates, including non-tactile edges. Interior vertices retain their shape
under interpolated endpoint displacement. Observations require explicit scope.
"""
import copy
import hashlib
import json
import math
import numpy as np
from scipy.optimize import least_squares
from pyproj import Transformer
from shapely.geometry import LineString, shape
from shapely.ops import transform


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def positive(value, label):
    if type(value) not in (int,float) or not math.isfinite(value) or value<=0:
        raise ValueError(label+' deve ser positivo e finito.')
    return float(value)


def wrap(angle):
    return (angle+180)%360-180


class Network:
    def __init__(self,base):
        self.base=base;self.segments={s['id']:s for s in base['segments']}
        coordinates=[p for s in self.segments.values() for p in s['geometry']['coordinates']]
        if not coordinates:raise ValueError('Base sem segmentos.')
        lon,lat=np.mean(coordinates,axis=0)
        if not -80<=lat<=84:raise ValueError('Latitude fora do domínio UTM.')
        self.crs=f'EPSG:{(32600 if lat>=0 else 32700)+min(60,int((lon+180)//6)+1)}'
        self.forward=Transformer.from_crs('EPSG:4326',self.crs,always_xy=True)
        self.inverse=Transformer.from_crs(self.crs,'EPSG:4326',always_xy=True)
        self.nodes={};self.lines={};self.ends={};self.unlinked=[];self.conflicts=[]
        for sid,s in self.segments.items():
            pts=np.array([self.forward.transform(*p) for p in s['geometry']['coordinates']])
            attrs=s['attributes'];ends=(attrs.get('nodeA'),attrs.get('nodeB'))
            if not all(isinstance(n,str) and n for n in ends):self.unlinked.append(sid);continue
            if ends[0]==ends[1]:self.unlinked.append(sid);continue
            for n,p in zip(ends,(pts[0],pts[-1])):
                if n in self.nodes and np.linalg.norm(self.nodes[n]-p)>.02:self.conflicts.append(n)
                else:self.nodes[n]=p
            self.lines[sid]=pts;self.ends[sid]=ends

    def shifted(self,sid,nodes):
        pts=self.lines[sid];a,b=self.ends[sid]
        distances=np.r_[0,np.cumsum(np.linalg.norm(np.diff(pts,axis=0),axis=1))]
        t=distances/max(distances[-1],1e-12)
        return pts+(1-t[:,None])*(nodes[a]-self.nodes[a])+t[:,None]*(nodes[b]-self.nodes[b])

    def route(self,visits):
        if not isinstance(visits,list) or not 1<=len(visits)<=200:raise ValueError('Informe de 1 a 200 passagens ordenadas.')
        result=[]
        for i,v in enumerate(visits):
            sid=v.get('segment_id');direction=v.get('direction','A-B')
            if sid not in self.ends or direction not in ('A-B','B-A'):raise ValueError('Passagem sem segmento/nós/sentido válidos.')
            a,b=self.ends[sid]
            if direction=='B-A':a,b=b,a
            if result and result[-1]['end_node_id']!=a:raise ValueError('Percurso desconectado entre passagens.')
            pts=self.lines[sid] if direction=='A-B' else self.lines[sid][::-1]
            result.append(dict(visit_id=str(i+1),segment_id=sid,direction=direction,start_node_id=a,end_node_id=b,length_map_m=float(np.linalg.norm(np.diff(pts,axis=0),axis=1).sum())))
        return dict(visits=result,kind='circuit' if result[0]['start_node_id']==result[-1]['end_node_id'] else 'trajectory')

    def suggest(self):
        """Fundamental graph cycles, deterministic, unique edges (mission v3 safe)."""
        adjacency={}
        for sid,(a,b) in sorted(self.ends.items()):
            if self.segments[sid]['attributes'].get('piso_tatil') is not True:continue
            adjacency.setdefault(a,[]).append((b,sid));adjacency.setdefault(b,[]).append((a,sid))
        tree={};parent={};depth={};cycles=[];seen_edges=set()
        for start in sorted(adjacency):
            if start in depth:continue
            depth[start]=0;parent[start]=None;stack=[start]
            while stack:
                a=stack.pop()
                for b,sid in adjacency[a]:
                    if sid in seen_edges:continue
                    seen_edges.add(sid)
                    if b not in depth:depth[b]=depth[a]+1;parent[b]=a;tree[b]=sid;stack.append(b);continue
                    left=[];right=[];x,y=a,b
                    while x!=y:
                        if depth[x]>=depth[y]:left.append((x,parent[x],tree[x]));x=parent[x]
                        else:right.append((parent[y],y,tree[y]));y=parent[y]
                    path=left+right[::-1]+[(b,a,sid)]
                    if 2<=len(path)<=100:
                        visits=[dict(segment_id=e,direction='A-B' if self.ends[e]==(u,v) else 'B-A') for u,v,e in path]
                        cycles.append(self.route(visits))
        return sorted(cycles,key=lambda c:(len(c['visits']),str(c['visits'])))[:30]

    def propose(self,request):
        if self.conflicts:raise ValueError('Nós compartilhados com coordenadas divergentes: revise a base antes de ajustar.')
        observations=request.get('observations',[])
        if not isinstance(observations,list) or not 1<=len(observations)<=500:raise ValueError('Informe de 1 a 500 observações.')
        fixed=request.get('fixed_nodes',[])
        if not isinstance(fixed,list) or len(set(fixed))!=len(fixed) or any(n not in self.nodes for n in fixed):raise ValueError('Âncoras inválidas.')
        # Unlinked edges may share a physical endpoint. Freeze coincident explicit
        # nodes instead of silently disconnecting them; no inferred new topology.
        fixed=set(fixed)
        for sid in self.unlinked:
            for p in (self.segments[sid]['geometry']['coordinates'][0],self.segments[sid]['geometry']['coordinates'][-1]):
                xy=np.array(self.forward.transform(*p))
                fixed.update(n for n,q in self.nodes.items() if np.linalg.norm(xy-q)<.05)
        clean=[]
        for o in observations:
            if not isinstance(o,dict) or not isinstance(o.get('source'),str) or not o['source'].strip():raise ValueError('Toda observação precisa de fonte.')
            kind=o.get('kind');value=o.get('value');sigma=positive(o.get('sigma'),'Incerteza')
            if type(value) not in (int,float) or not math.isfinite(value):raise ValueError('Valor inválido.')
            if kind=='length':
                if o.get('segment_id') not in self.lines or o.get('reference')!='map_endpoints' or o.get('quantity')!='horizontal':raise ValueError('Comprimento exige segmento, extremos do mapa e projeção horizontal. Converta/valide centros dos alertas antes.')
                positive(value,'Comprimento')
            elif kind=='distance':
                if o.get('from_node') not in self.nodes or o.get('to_node') not in self.nodes:raise ValueError('Diagonal exige dois nós da base.')
                positive(value,'Distância')
            elif kind=='turn':
                a,b=o.get('incoming'),o.get('outgoing');node=o.get('node_id')
                if a==b or a not in self.ends or b not in self.ends or node not in self.ends[a] or node not in self.ends[b] or not -180<=value<=180:raise ValueError('Ângulo exige nó compartilhado e duas arestas distintas; positivo = esquerda.')
            else:raise ValueError('Tipo de observação inválido.')
            clean.append(copy.deepcopy(o))
        # Limit the solve to nodes incident on observations and their edges.
        affected=set()
        for o in clean:
            if o['kind']=='length':affected.update(self.ends[o['segment_id']])
            elif o['kind']=='distance':affected.update([o['from_node'],o['to_node']])
            else:affected.update(self.ends[o['incoming']]+self.ends[o['outgoing']])
        free=sorted(affected-fixed)
        if not free:raise ValueError('Nenhum nó livre nas observações.')
        prior=positive(request.get('prior_sigma_m',.5),'Peso conservador');limit=positive(request.get('max_displacement_m',2),'Limite de deslocamento')
        if limit>20 or prior>20:raise ValueError('Use limites de até 20 m neste piloto.')
        origin=np.array([self.nodes[n] for n in free])
        def nodes_for(x):return self.nodes|{n:p for n,p in zip(free,origin+x.reshape(-1,2))}
        def predicted(o,nodes):
            if o['kind']=='length':return float(np.linalg.norm(np.diff(self.shifted(o['segment_id'],nodes),axis=0),axis=1).sum())
            if o['kind']=='distance':return float(np.linalg.norm(nodes[o['from_node']]-nodes[o['to_node']]))
            node=o['node_id'];vectors=[]
            for sid in (o['incoming'],o['outgoing']):
                pts=self.shifted(sid,nodes);v=pts[1]-pts[0] if self.ends[sid][0]==node else pts[-2]-pts[-1];vectors.append(v)
            incoming=-vectors[0];outgoing=vectors[1]
            return math.degrees(math.atan2(incoming[0]*outgoing[1]-incoming[1]*outgoing[0],float(np.dot(incoming,outgoing))))
        def difference(o,nodes):
            delta=predicted(o,nodes)-o['value'];return wrap(delta) if o['kind']=='turn' else delta
        training=[o for o in clean if not o.get('holdout')]
        if not training:raise ValueError('Reserve ao menos uma observação para o ajuste.')
        def residual(x):
            nodes=nodes_for(x)
            return np.r_[[difference(o,nodes)/o['sigma'] for o in training],x/prior]
        fit=least_squares(residual,np.zeros(len(free)*2),bounds=(-limit,limit),loss='soft_l1',max_nfev=200)
        nodes=nodes_for(fit.x);changes=[];warnings=[]
        buildings=[]
        for f in self.base['geojson']['features']:
            prop=f.get('properties',{})
            if f['geometry']['type'] in ('Polygon','MultiPolygon') and (prop.get('type') in ('building','edificacao','building_polygon') or prop.get('source_layer_id')=='edificacoes-contornos' or prop.get('building')):
                buildings.append((f['id'],transform(self.forward.transform,shape(f['geometry']))))
        if not buildings:warnings.append('Base sem polígonos identificados de edificações: colisões não verificadas.')
        for sid in self.lines:
            pts=self.shifted(sid,nodes);movement=float(np.linalg.norm(pts-self.lines[sid],axis=1).max())
            if movement<1e-6:continue
            conflicts=[bid for bid,poly in buildings if LineString(pts).intersects(poly.buffer(-.02))]
            attrs=self.segments[sid]['attributes']
            changes.append(dict(segment_id=sid,segment_number=self.segments[sid]['number'],segment_revision=self.segments[sid]['rev'],before=self.segments[sid]['geometry'],after=dict(type='LineString',coordinates=[list(self.inverse.transform(*p)) for p in pts]),max_displacement_m=movement,building_conflicts=conflicts,requires_review=True,tactile=attrs.get('piso_tatil') is True))
        checks=[dict(observation=o,before=predicted(o,self.nodes),after=predicted(o,nodes),residual=difference(o,nodes),normalized_residual=difference(o,nodes)/o['sigma']) for o in clean]
        warnings+=['Proposta experimental: regularização conserva a forma, mas não torna a rede observável.','Vínculos com símbolos e passagens cobertas precisam de conferência no Editor antes de aplicar.']
        if not fixed:warnings.append('Sem âncoras explícitas; georreferenciamento mantido apenas pelo prior da base.')
        if not any(o.get('holdout') for o in clean):warnings.append('Sem medida independente reservada para validação.')
        if any(abs(c['normalized_residual'])>3 for c in checks):warnings.append('Há observações com discrepância superior a três vezes a incerteza informada.')
        return dict(schema='tactile-network-proposal/1',base_id=self.base['id'],base_fingerprint=fingerprint(self.base),map_revision=self.base['map_revision'],project_id=self.base['project_id'],metric_crs=self.crs,solver_success=bool(fit.success),status='requires_review',can_apply=False,changes=changes,checks=checks,fixed_nodes=sorted(fixed),warnings=warnings,request=copy.deepcopy(request))


def observed_traverse(legs,closed=False):
    """Unadjusted sketch from horizontal length and true azimuth per visit.
    Repeated segments have separate visit IDs. Does not force loop closure.
    """
    if not isinstance(legs,list) or not 1<=len(legs)<=200:raise ValueError('Percurso inválido.')
    points=[[0.,0.]];ids=set()
    for leg in legs:
        ident=leg.get('visit_id')
        if not isinstance(ident,str) or not ident or ident in ids:raise ValueError('Cada passagem precisa de identificador único.')
        ids.add(ident);length=positive(leg.get('length_m'),'Comprimento')
        angle=leg.get('azimuth_deg')
        if type(angle) not in (int,float) or not math.isfinite(angle) or not 0<=angle<360:raise ValueError('Azimute verdadeiro entre 0 e 360 graus.')
        if not leg.get('source'):raise ValueError('Informe a fonte de cada passagem.')
        a=math.radians(angle);x,y=points[-1];points.append([x+length*math.sin(a),y+length*math.cos(a)])
    residual=float(np.linalg.norm(points[-1]))
    return dict(points_m=points,closed_requested=bool(closed),closure_error_m=residual if closed else None,total_m=sum(l['length_m'] for l in legs),legs=copy.deepcopy(legs),warning='Croqui observado sem ajuste. Azimute magnético exige correção; orientação do celular não equivale à do caminho.')
