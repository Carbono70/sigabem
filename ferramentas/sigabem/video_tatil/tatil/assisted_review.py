"""Ordered, persistent human/video review. No remote inference."""
import math
from copy import deepcopy
from .surrounding_floor import require

KINDS={'start','finish','segment','angle','occurrence','review_mode','accept_proposal','boundary_batch','segment_landmark'}
LABELS={'manhole':'Tampa ou bueiro','broken':'Placa quebrada','missing':'Placa faltante','obstruction':'Obstrução','water':'Água acumulada','drain':'Ralo / grelha / canaleta','uneven':'Desnível / afundamento','arrangement':'Arranjo tátil a conferir','transition':'Mudança de material / cor / dimensão','covered':'Piso encoberto / sujeira','other':'Outra ocorrência','normal':'Sem ocorrência neste quadro'}

def apply_assisted(r,req,duration,count):
    from .geometry_evidence import number
    kind=req['kind'];t=req.get('seconds');i=req.get('index')
    if kind in ('start','finish','occurrence','angle'):
        require(number(t,0,duration),'Instante inválido.')
    if kind in ('segment','angle'):
        require(type(i) is int and 0<=i<count-(1 if kind=='angle' else 0),'Segmento/junção inválido.')
    if kind=='segment_landmark':
        require(type(i) is int and 0<=i<count and number(t,0,duration),'Referência de segmento inválida.')
        require(req.get('reference') in ('first_directional','reported_start'),'Tipo de referência inválido.')
        r.setdefault('landmarks',{})[str(i)]=dict(seconds=t,reference=req['reference'],needs_confirmation=req['reference']=='reported_start',source='human_video_reference')
    elif kind=='boundary_batch':
        marks=req.get('marks');require(isinstance(marks,list) and len(marks)<=max(0,count-1) and (len(marks)>0 or count==1 and req.get('finish_seconds') is not None),'Quantidade de junções inválida.')
        start=r.get('start',{}).get('seconds',0);end=req.get('finish_seconds') if req.get('finish_seconds') is not None else r.get('finish',{}).get('seconds',duration)
        require(number(end,0,duration) and end>start,'Fim inválido.')
        require(req.get('finish_seconds') is None or len(marks)==count-1,'Marque as junções antes do fim.')
        require(all(number(t,start,end) and start<t<end for t in marks) and all(b>a for a,b in zip(marks,marks[1:])),'Marcas devem estar em ordem e entre início e fim.')
        require(all(int(k)<len(marks) or b['seconds']>marks[-1] for k,b in r.get('boundaries',{}).items()),'Uma marca humana posterior conflita com esta sequência. Complete a marcação até ultrapassá-la ou corrija essa marca antes de salvar.')
        for i,t in enumerate(marks):
            old=r.get('boundaries',{}).get(str(i))
            if not old or abs(old['seconds']-t)>.001:
                r.get('turns',{}).pop(str(i),None)
                for k in (str(i),str(i+1)):r.get('segments',{}).pop(k,None)
            r.setdefault('boundaries',{})[str(i)]=dict(seconds=t,source='human_keyboard_sequence',reference='junction_center')
            r.get('decisions',{}).pop('boundary-'+str(i),None)
        r['boundary_sequence']=dict(marks=marks,reference='junction_center',complete=len(marks)==count-1)
        if req.get('finish_seconds') is not None:r['finish']=dict(seconds=end,source='human_keyboard_sequence');r.get('segments',{}).pop(str(count-1),None)
    elif kind=='review_mode':
        require(req.get('value') in ('proposal','assisted'),'Modo inválido.');r['review_mode']=req['value']
    elif kind=='accept_proposal':
        r['proposal_acceptance']=dict(accepted=True,source='coordinator_review',run_id=req.get('run_id'),boundary_algorithm=req.get('boundary_algorithm'),scan_completed_at=req.get('scan_completed_at'),note=str(req.get('note',''))[:1000])
    elif kind in ('start','finish'):
        start=t if kind=='start' else r.get('start',{}).get('seconds',0)
        end=t if kind=='finish' else r.get('finish',{}).get('seconds',duration)
        require(start<end,'O início deve preceder o fim.')
        require(all(start<b['seconds']<end for b in r.get('boundaries',{}).values()),'Os limites devem conter as junções confirmadas.')
        value=dict(seconds=t,source='human_video_review')
        if kind=='start':
            az=req.get('azimuth_deg');require(az is None or number(az,0,360),'Azimute inválido.')
            origin=req.get('direction_source','map');require(origin in ('map','field_heading','operator'),'Origem da direção inválida.')
            value.update(azimuth_deg=az,direction_source=origin)
        r[kind]=value;r['segments']={}
    elif kind=='segment':
        require(req.get('assessment') in ('reviewed','not_evaluated'),'Situação de avaliação inválida.')
        counts=req.get('counts')
        if counts is not None:
            require(isinstance(counts,dict) and set(counts)=={'direcional','alerta','indeterminado'} and all(type(v) is int and 0<=v<=100000 for v in counts.values()),'Contagens devem ser inteiras e não negativas.')
        r.setdefault('segments',{})[str(i)]=dict(interval_seconds=req.get('interval_seconds'),assessment=req['assessment'],counts=counts,notes=str(req.get('notes',''))[:2000],source='human_video_review')
    elif kind=='angle':
        boundary=r.get('boundaries',{}).get(str(i));require(boundary is not None,'Confirme primeiro o quadro da junção.')
        angle=req.get('signed_turn_deg');require(number(angle,-180,180),'Ângulo deve estar entre -180° e 180°.')
        require(t<duration,'Quadro fora do vídeo.')
        lines=req.get('lines',[])
        require(isinstance(lines,list) and (not lines or len(lines)==4) and all(isinstance(p,list) and len(p)==2 and all(number(v,0,1) for v in p) for p in lines),'Linhas inválidas.')
        r.setdefault('turns',{})[str(i)]=dict(seconds=t,source='human_visual_estimate',measurement=dict(signed_turn_deg=angle,method='interactive_schematic_review',lines=lines,perspective_corrected=False,limitations=['Estimativa visual validada pelo revisor; não é medição fotogramétrica.']))
        r.get('decisions',{}).pop('turn-'+str(i),None)
    elif kind=='occurrence':
        ident=req.get('occurrence_id');require(isinstance(ident,str) and 0<len(ident)<=100 and all(c.isalnum() or c in '-_' for c in ident),'Ocorrência inválida.')
        category=req.get('category');require(category in LABELS,'Tipo de ocorrência inválido.')
        require(req.get('status') in ('confirmed','rejected'),'Situação inválida.')
        end=req.get('end_seconds');require(end is None or number(end,t,duration),'Fim da ocorrência inválido.')
        location=req.get('location','strip');require(location in ('strip','support','side'),'Local inválido.')
        r.setdefault('occurrences',{})[ident]=dict(id=ident,seconds=t,end_seconds=end,location=location,category=category,region=req.get('region','wide') if req.get('region','wide') in ('wide','strip','upper') else 'wide',label=LABELS[category],status=req['status'],notes=str(req.get('notes',''))[:2000],source='human_video_review')
    if kind!='accept_proposal':r.pop('proposal_acceptance',None)
    return r

def enrich(video,review,run):
    """Arrange the walkthrough: start, events/segment, boundary, angle, repeat."""
    rows=video['rows'];original=video['validations'];duration=video['video']['metadata']['duration_seconds']
    def heading(row):
        a,b=row['coordinates'][0],row['coordinates'][-1]
        return math.degrees(math.atan2((b[0]-a[0])*math.cos(math.radians(a[1])),b[1]-a[1]))%360
    start=review.get('start',{});finish=review.get('finish',{})
    validations=[dict(id='start',kind='start',title='Confirmar início e direção',seconds=start.get('seconds',0),status='confirmed' if start else 'pending',azimuth_deg=start.get('azimuth_deg') if start.get('azimuth_deg') is not None else heading(rows[0]) if rows else 0,direction_source=start.get('direction_source','map'),reason='Confirme o início visível. A direção do mapa é a referência inicial; bússola do aparelho não é automaticamente direção da caminhada.')]
    occurrences=list(review.get('occurrences',{}).values())
    video['occurrences'].extend(o for o in occurrences if o['status']=='confirmed' and o['category']!='normal')
    for i,row in enumerate(rows):
        own=review.get('segment_conditions',{}).get(str(i),{});row['conditions']={**review.get('conditions',{}),**own};row['condition_sources']={k:'segment' if k in own else 'route' for k in row['conditions']}
        a,b=row['interval_seconds'];warning=next((w for w in video.get('consistency_warnings',[]) if w['index']==i),None);saved=review.get('segments',{}).get(str(i)) if not row.get('review_stale') else None
        for q in original:
            if q['kind']=='alert' and a<=q['seconds']<b:validations.append(q)
        validations.append(dict(id=f'segment-{i}',kind='segment',index=i,title=f"Revisar segmento {row['number']}",seconds=a,end_seconds=b,status='confirmed' if saved else 'pending',assessment=saved.get('assessment') if saved else 'not_evaluated',landmark=review.get('landmarks',{}).get(str(i)),counts=saved.get('counts') if saved and saved.get('counts') else row['estimated_counts'],notes=saved.get('notes','') if saved else '',reason=('Os limites mudaram; a revisão anterior deste trecho precisa ser refeita. ' if row.get('review_stale') else '')+('ATENÇÃO: '+' '.join(warning['reasons'])+' ' if warning else '')+'Assista ao trecho, confira placas e registre ocorrências. Sem avaliação não equivale a piso sem problemas.'))
        for kind in ('boundary','turn'):
            q=next((deepcopy(q) for q in original if q['id']==f'{kind}-{i}'),None)
            if q:
                if kind=='turn':
                    q['blocked']=str(i) not in review.get('boundaries',{})
                    q['map_angle_deg']=round((heading(row)-heading(rows[i+1])+180)%360-180,1)
                    q['reason']='Confirme o quadro da junção antes de ajustar o ângulo. Positivo: esquerda; negativo: direita; zero: seguir em frente.'
                validations.append(q)
    validations.append(dict(id='finish',kind='finish',title='Confirmar fim do percurso',seconds=finish.get('seconds',duration),status='confirmed' if finish else 'pending',reason='Confirme o último ponto visível, inclusive o alerta final.'))
    validations.extend(q for q in original if q['kind'] in ('coverage','analysis','route'))
    video.update(validations=validations,questions=[q for q in validations if q['status']=='pending'],review_mode=review.get('review_mode','proposal'),proposal_acceptance=review.get('proposal_acceptance'),occurrence_assessment='not_evaluated')
    return video

def attach_scan(state,video,execution_id=None):
    import json
    file=state.root/'occurrence-scans'/(video['video']['sha256']+'.json')
    scan=json.loads(file.read_text(encoding='utf-8')) if file.exists() else dict(status='not_evaluated',candidates=[])
    from .junction_learning import status
    video['junction_learning']=status(state)
    from .review_baseline import comparison
    video['review_comparison']=comparison(state,video['video']['sha256'],video['geometry_review'],execution_id)
    video['occurrence_scan']=scan
    accepted=video.get('proposal_acceptance')
    if accepted and (accepted.get('boundary_algorithm')!=video.get('boundary_algorithm') or accepted.get('run_id')!=video.get('run_id') or accepted.get('scan_completed_at')!=scan.get('completed_at')):
        video['proposal_acceptance']=None;video['acceptance_stale']=True
    reviewed=video['geometry_review'].get('occurrences',{})
    candidates={c['id']:dict(c) for c in scan.get('candidates',[])}
    candidates.update({k:dict(candidates.get(k,{}),**v) for k,v in reviewed.items()})
    for c in candidates.values():
        c.setdefault('status','pending');c.setdefault('label',LABELS.get(c.get('category'),'Ocorrência'))
        q=dict(c,id='occurrence-'+c['id'],occurrence_id=c['id'],kind='occurrence',title=c['label'],reason='Candidato visual local; confirme, corrija ou rejeite. Similaridade não é probabilidade de acerto.')
        index=next((i for i,v in enumerate(video['validations']) if v['kind']=='segment' and v['seconds']<=c['seconds']<=v['end_seconds']),len(video['validations'])-1)
        video['validations'].insert(index,q)
    video['questions']=[q for q in video['validations'] if q['status']=='pending']
    from .visual_motion import attach_measurements
    attach_measurements(state,video,execution_id)
    from .conformity import build
    video['conformity']=build(video)
    video['occurrence_assessment']='candidates_detected' if scan.get('candidates') else 'not_detected_in_sample' if scan.get('status')=='complete' else 'not_evaluated'
    return video
