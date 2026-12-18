"""Shared video-derived geometry review, independent of map dimensions."""
import math
from copy import deepcopy
from .surrounding_floor import require
from .curve_geometry import turn_measurement


def number(v,low,high):return type(v) in (int,float) and math.isfinite(v) and low<=v<=high


def _apply_review(previous,req,duration,visit_count,route_revision):
    require(req.get('route_revision')==route_revision,'Percurso mudou; recarregue.')
    r=deepcopy(previous) if previous.get('route_revision')==route_revision else {}
    r['route_revision']=route_revision;kind=req.get('kind');t=req.get('seconds')
    from .assisted_review import KINDS, apply_assisted
    if kind=='studio_segment':
        r=apply_assisted(r,dict(req,kind='segment'),duration,visit_count)
        for alert in req.get('alert_depths',[]):r=_apply_review(r,dict(alert,kind='alert',route_revision=route_revision),duration,visit_count,route_revision)
        return r
    if kind=='studio_junction':
        boundary=dict(req,kind='boundary',seconds=req.get('passage_seconds'))
        r=_apply_review(r,boundary,duration,visit_count,route_revision)
        return apply_assisted(r,dict(req,kind='angle'),duration,visit_count)
    if kind in KINDS:return apply_assisted(r,req,duration,visit_count)
    if kind!='accept_proposal':r.pop('proposal_acceptance',None)
    if kind=='decision':
        ident=req.get('validation_id');require(isinstance(ident,str) and len(ident)<100,'Validação inválida.')
        require(req.get('decision') in ('rejected','pending'),'Decisão inválida.')
        r.setdefault('decisions',{})[ident]=req['decision']
        group,_,index=ident.partition('-')
        field={'turn':'turns','boundary':'boundaries','alert':'alerts'}.get(group)
        if field:r.get(field,{}).pop(index,None)
        if group=='boundary':
            r.get('turns',{}).pop(index,None)
            for k in (index,str(int(index)+1)):
                r.get('segments',{}).pop(k,None)
        if ident=='coverage':r.pop('coverage',None)
    elif kind=='topology':
        operation=req.get('operation');indices=req.get('indices',[])
        require(operation in ('merge','split','remove'),'Operação inválida.')
        require(isinstance(indices,list) and indices and all(type(i) is int and 0<=i<visit_count for i in indices),'Segmentos inválidos.')
        require((operation=='merge' and len(indices)>=2 and sorted(indices)==list(range(min(indices),max(indices)+1))) or (operation!='merge' and len(indices)==1),'Fusão exige segmentos consecutivos.')
        require(operation!='split' or number(t,0,duration),'Instante inválido.')
        r.setdefault('topology_proposals',[]).append(dict(operation=operation,indices=indices,seconds=t,note=str(req.get('note',''))[:2000],status='pending_coordinator',route_revision=route_revision))
    elif kind in ('boundary','turn'):
        i=req.get('index');require(type(i) is int and 0<=i<visit_count-1,'Junção inválida.')
        require(number(t,0,duration) and 0<t<duration,'Instante inválido.')
        if kind=='boundary':
            r.pop('boundary_sequence',None)
            require(all((int(k)<i and b['seconds']<t) or (int(k)>i and b['seconds']>t) or int(k)==i for k,b in r.get('boundaries',{}).items()),'Instantes devem seguir a ordem do percurso.')
            require(r.get('start',{}).get('seconds',0)<t<r.get('finish',{}).get('seconds',duration),'Junção fora dos limites confirmados.')
            old=r.get('boundaries',{}).get(str(i))
            affected=any((r.get('segments',{}).get(str(k),{}).get('interval_seconds') or [None,None])[side] not in (None,t) for k,side in ((i,1),(i+1,0)))
            if (old and abs(old['seconds']-t)>.001) or affected:
                r.get('turns',{}).pop(str(i),None)
                for k in (str(i),str(i+1)):r.get('segments',{}).pop(k,None)
            r.setdefault('boundaries',{})[str(i)]=dict(seconds=t,source='human_video_review',reference=req.get('reference','junction_center') if req.get('reference') in ('junction_center','reported_segment_start') else 'junction_center')
        else:
            measurement=turn_measurement(req.get('points'))
            r.setdefault('turns',{})[str(i)]=dict(seconds=t,measurement=measurement,source='video_plane_homography')
    elif kind=='coverage':
        require(req.get('value') in ('full','partial'),'Cobertura inválida.');r['coverage']=req['value']
    elif kind=='scale':
        require(number(req.get('tile_cm'),5,100),'Informe a dimensão da placa, entre 5 e 100 cm.')
        gap=req.get('joint_mm');require(gap is None or number(gap,0,100),'Junta deve ser informada em milímetros, ou ficar vazia.')
        r['scale']=dict(tile_cm=req['tile_cm'],joint_mm=gap,source='operator_confirmed')
    elif kind=='alert':
        ident=req.get('alert_id');require(isinstance(ident,str) and 0<len(ident)<100,'Conjunto inválido.')
        require(number(req.get('crossed_tiles'),0,100),'Informe quantas placas são atravessadas no sentido do percurso.')
        require(number(t,0,duration),'Instante inválido.')
        r.setdefault('alerts',{})[ident]=dict(seconds=t,crossed_tiles=req['crossed_tiles'],source='human_video_review')
    else:raise ValueError('Tipo de validação inválido.')
    ident={'boundary':'boundary-'+str(req.get('index')),'turn':'turn-'+str(req.get('index')),'alert':'alert-'+str(req.get('alert_id')),'coverage':'coverage'}.get(kind)
    if ident:r.get('decisions',{}).pop(ident,None)
    return r


def measured_chain(rows,turns):
    """Local coordinates only. Missing evidence breaks the chain, never fills from map."""
    heading=0.;cursor=[0.,0.];chain=[];connected=True
    for i,row in enumerate(rows):
        if i:
            turn=turns.get(str(i-1))
            if not turn:connected=False
            else:heading+=math.radians(turn['measurement']['signed_turn_deg'])
        length=row.get('estimated_length_m')
        if length is None:connected=False
        if connected:
            end=[cursor[0]+length*math.cos(heading),cursor[1]+length*math.sin(heading)]
            chain.append(dict(index=i,points_m=[cursor[:],end],heading_relative_deg=math.degrees(heading)))
            cursor=end
        else:chain.append(dict(index=i,points_m=None,heading_relative_deg=None))
    return dict(legs=chain,complete=connected and bool(rows),closure_error_m=round(math.hypot(*cursor),3) if connected and rows else None,orientation='relative_to_first_segment',source='video_and_operator_scale')

def proposed_chain(rows,turns,start=None):
    """Complete draft with explicit priors; never substitute raw observations."""
    if not rows:return measured_chain(rows,turns)
    origin=rows[0]['coordinates'][0];factor=111195*math.cos(math.radians(origin[1]))
    def bearing(row):
        a,b=row['coordinates'][0],row['coordinates'][-1]
        return math.atan2((b[1]-a[1])*111195,(b[0]-a[0])*factor)
    heading=math.radians(90-start['azimuth_deg']) if start and start.get('azimuth_deg') is not None else bearing(rows[0]);cursor=[0.,0.];chain=[]
    for i,row in enumerate(rows):
        turn=turns.get(str(i-1)) if i else None
        if i:heading+=math.radians(turn['measurement']['signed_turn_deg']) if turn else (bearing(row)-bearing(rows[i-1])+math.pi)%(2*math.pi)-math.pi
        length=row.get('estimated_length_m');source='video' if length is not None else 'map_prior'
        if length is None:length=row['map_length_m']
        end=[cursor[0]+length*math.cos(heading),cursor[1]+length*math.sin(heading)]
        chain.append(dict(index=i,points_m=[cursor[:],end[:]],length_source=source,angle_source=turn.get('source','video_confirmed') if turn else 'map_prior',observed_length_m=row.get('estimated_length_m')));cursor=end
    residual=math.hypot(*cursor)
    closed=math.dist(rows[0]['coordinates'][0],rows[-1]['coordinates'][-1])<.00001
    weights=[0. if i==0 or str(i) in turns or str(i-1) in turns else 4. if l['length_source']=='map_prior' or l['angle_source']=='map_prior' else 1. for i,l in enumerate(chain)];offset=[0.,0.]
    for l,w in zip(chain,weights):
        a,b=l['points_m'];a=[a[j]-offset[j] for j in (0,1)]
        delta=[cursor[j]*w/sum(weights) if closed and sum(weights)>0 else 0 for j in (0,1)]
        offset=[offset[j]+delta[j] for j in (0,1)];b=[b[j]-offset[j] for j in (0,1)]
        l.update(points_m=[a,b],coordinates=[[origin[0]+p[0]/factor,origin[1]+p[1]/111195] for p in (a,b)],proposal_length_m=round(math.dist(a,b),2),closure_adjustment_m=round(math.hypot(*delta),3))
    return dict(legs=chain,complete=True,closure_error_m=round(residual,3) if closed else None,closed=closed,circuit_closure_adjusted=closed and sum(weights)>0,unresolved_closure=closed and sum(weights)==0 and residual>.01,orientation='operator_heading' if start and start.get('direction_source')!='map' else 'initial_map_bearing',source='video_with_explicit_map_priors',requires_approval=True)


def apply_review(previous,req,duration,visit_count,route_revision):
    """Bounded persistent undo; existing store history is the durable archive."""
    require(req.get('route_revision')==route_revision,'Percurso mudou; recarregue.')
    before=deepcopy(previous) if previous.get('route_revision')==route_revision else {}
    undo=before.pop('undo_stack',[]);redo=before.pop('redo_stack',[])
    kind=req.get('kind')
    if kind in ('undo','redo'):
        source=undo if kind=='undo' else redo
        require(bool(source),'Nenhuma alteração para desfazer/refazer.')
        result=source.pop()
        if kind=='undo':redo.append(before)
        else:undo.append(before)
    elif kind=='reset_review':
        result=dict(route_revision=route_revision,review_mode='assisted',studio_mode='manual',review_epoch=req.get('_review_epoch'))
        if before.get('scale'):result['scale']=before['scale']
        # Reset is archived by the store, but old labels must not reenter via Undo.
        undo=[];redo=[]
    elif kind=='conformity_review':
        require(isinstance(req.get('_validated_conformity'),dict),'Verificação não validada pelo servidor.')
        result=deepcopy(before);result.setdefault('conformity',{})[req['case_id']]=req['_validated_conformity'];result.pop('proposal_acceptance',None);undo.append(before);redo=[]
    elif kind=='conditions':
        i=req.get('index');require(i is None or type(i) is int and 0<=i<visit_count,'Segmento inválido.')
        values=req.get('values',{});require(isinstance(values,dict),'Condições inválidas.')
        allowed={'moisture':{'unknown','dry','damp','wet'},'cleanliness':{'unknown','clean','partial','dirty'},'conservation':{'unknown','good','regular','poor'}}
        require(all(k in allowed and v in allowed[k] for k,v in values.items()),'Condição inválida.')
        result=deepcopy(before)
        if i is None:result['conditions']=values
        else:result.setdefault('segment_conditions',{})[str(i)]=values
        undo.append(before);redo=[]
    elif kind=='scale_zone':
        a=req.get('seconds');b=req.get('end_seconds');tile=req.get('tile_cm')
        require(number(a,0,duration) and number(b,0,duration) and a<b and number(tile,5,100),'Intervalo/dimensão inválidos.')
        ident=str(req.get('id',''))[:80];require(bool(ident),'Identificação inválida.')
        result=deepcopy(before);zones=[z for z in result.get('scale_zones',[]) if z['id']!=ident]
        require(all(b<=z['seconds'] or a>=z['end_seconds'] for z in zones),'Intervalos de dimensão não podem se sobrepor.')
        if not req.get('remove'):zones.append(dict(id=ident,seconds=a,end_seconds=b,tile_cm=tile,source='operator_confirmed'))
        result['scale_zones']=sorted(zones,key=lambda z:z['seconds']);undo.append(before);redo=[]
    elif kind=='studio_mode':
        require(req.get('value') in ('manual','watch'),'Modo inválido.')
        result=deepcopy(before);result['studio_mode']=req['value'];result['review_mode']='assisted'
    else:
        result=_apply_review(before,req,duration,visit_count,route_revision)
        undo.append(before);redo=[]
    result['route_revision']=route_revision
    result['undo_stack']=undo[-30:];result['redo_stack']=redo[-30:]
    return result
