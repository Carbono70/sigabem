"""Evidence-led route sketches. Map priors never masquerade as video measurements."""
import json, math
from pathlib import Path
from .video import atomic_json
from .surrounding_floor import require


def distance(a,b):
    return math.hypot((b[0]-a[0])*111195*math.cos(math.radians((a[1]+b[1])/2)),(b[1]-a[1])*111195)


def route_segments(mission,base):
    lookup={s['id']:s for s in base['segments']};rows=[]
    for visit in mission.get('visits',[]):
        s=lookup.get(visit['segment_id'])
        if not s:continue
        coords=s['geometry']['coordinates'];coords=coords if visit.get('direction','A-B')=='A-B' else coords[::-1]
        rows.append(dict(segment_id=s['id'],number=s['number'],direction=visit.get('direction','A-B'),coordinates=coords,map_length_m=round(sum(distance(a,b) for a,b in zip(coords,coords[1:])),2)))
    return rows


def connected_context(base,legs,context):
    route_ids={l['segment_id'] for l in legs}
    route_segments=[s for s in base['segments'] if s['id'] in route_ids]
    nodes={s.get('attributes',{}).get(k) for s in route_segments for k in ('nodeA','nodeB')}-{None}
    neighbors=[s for s in base['segments'] if s['id'] not in route_ids and any(s.get('attributes',{}).get(k) in nodes for k in ('nodeA','nodeB'))]
    return context+[dict(type='Feature',geometry=s['geometry'],properties=dict(name='Segmento '+str(s['number']),neighbor_number=s['number'])) for s in neighbors]


def build_report(state,key):
    catalog=state.filming.summary();m=next((m for m in catalog['missions'] if m['id']==key),None)
    if m is None:return build_field_report(state,key)
    require(m is not None,'Missão não encontrada.')
    base=state.missions.detail('base',m['base_id']);legs=route_segments(m,base)
    planning_issues=[]
    pairs=list(zip(legs,legs[1:]))+([(legs[-1],legs[0])] if legs and m['route_kind']=='circuit' else [])
    for a,b in pairs:
        gap=distance(a['coordinates'][-1],b['coordinates'][0])
        if gap>.5:planning_issues.append(f"Extremos {a['number']} → {b['number']} separados por {gap:.1f} m no mapa; conferir sentido ou conexão.")
    executions=[e for e in catalog['executions'] if e['mission_id']==key]
    results=[]
    for e in executions:
        videos=[]
        for media in e['media']:
            runs=[]
            for a in e['analyses']:
                if a['upload']==media['upload']:
                    r,d=state.load(a['run_id']);from .reports import effective,read_review
                    runs.append((effective(r,read_review(d)),d))
            # The newest whole-route run is preferred; do not sum overlapping analyses.
            runs=[rd for rd in runs if (rd[0]['settings'].get('interval_ms') or [0,0])[0]==0 and (rd[0]['settings'].get('interval_ms') or [0,0])[1]>=media['metadata']['duration_seconds']*1000-1000]
            r=runs[-1][0] if runs else None
            floor=None
            try:floor=state.floor.detail(media['sha256'])
            except FileNotFoundError:pass
            reviews=e.get('geometry_reviews',{}).get(media['sha256'],{})
            if reviews.get('route_revision')!=m.get('revision',0):reviews={}
            from .assisted_review import attach_scan
            videos.append(attach_scan(state,analyze_route(legs,r,media,reviews,floor,learned_candidates(state,media['sha256'])),e['id']))
        results.append(dict(execution=e,videos=videos))
    # Context is spatially clipped in the client; retain building polygons and route lines.
    context=[f for f in base['geojson']['features'] if f['geometry']['type']=='LineString' or (f['geometry']['type']=='Polygon' and f['properties'].get('source_layer_id')=='edificacoes-contornos')]
    block=m['title'].rsplit(' ',1)[-1]
    hint=next((f['geometry'] for f in base['geojson']['features'] if 'entrada do Bloco '+block in (f.get('properties',{}).get('name') or '')),None)
    context=connected_context(base,legs,context)
    return dict(schema='tactile-route-analysis/1',mission=m,legs=legs,location_hint=hint,planning_issues=planning_issues,context=context,executions=results,can_apply=False,runtime_tokens=0)


def build_field_report(state,key):
    """Adapt field-app evidence to the same route view; retain its native provenance."""
    from .reports import effective,read_review
    original=state.missions.detail('mission',key)
    m=dict(original,route_kind='segment' if len(original['segments'])==1 else 'trajectory',visits=[dict(segment_id=s['id'],direction=original.get('contexts',{}).get(s['id'],{}).get('direction','A-B')) for s in original['segments']],origin='field_app')
    base=state.missions.detail('base',m['base_id']);legs=route_segments(m,base);results=[]
    allruns=[]
    for file in sorted(state.runs.glob('*/result.json'),key=lambda p:p.stat().st_mtime):
        r,d=state.load(file.parent.name);allruns.append(effective(r,read_review(d)))
    for e in state.missions.summary()['executions']:
        if e['evidence']['mission_id']!=key:continue
        review_file=state.root/'route-reviews'/(e['id']+'.json')
        saved=json.loads(review_file.read_text(encoding='utf-8')) if review_file.exists() else dict(revision=0,videos={})
        videos=[]
        for v in e['media']:
            if v['kind']!='video':continue
            candidates=[r for r in allruns if r['video']['sha256']==v['sha256']]
            r=candidates[-1] if candidates else None
            metadata=r['video'] if r else dict(duration_seconds=v.get('duration_s',0),width=v.get('width'),height=v.get('height'),fps=v.get('fps'))
            if not metadata.get('duration_seconds'):continue
            uploads=list(state.uploads.glob(v['sha256']+'.*'));upload=next((p.name for p in uploads if p.suffix in ('.webm','.mp4','.mov','.m4v','.mkv','.avi')),None)
            media=dict(sha256=v['sha256'],name=Path(v['file']).name,upload=upload,metadata=metadata,media_url=f"/mission-media/{e['id']}/{v['id']}",media_id=v['id'])
            floor=None
            try:floor=state.floor.detail(v['sha256'])
            except FileNotFoundError:pass
            review=saved['videos'].get(v['sha256'],{})
            if review.get('route_revision')!=m.get('revision',0):review={}
            report=analyze_route(legs,r,media,review,floor,learned_candidates(state,media['sha256']))
            failure=state.root/'analysis-failures'/(v['sha256']+'.json')
            if r is None and failure.exists():
                report['analysis_failure']=json.loads(failure.read_text(encoding='utf-8'))
                for q in report['questions']:
                    if q['id']=='analysis':q['reason']=report['analysis_failure']['error']
            sensor_samples=[]
            if e.get('sensor_hash'):
                raw=json.loads((state.missions.media/e['sensor_hash']).read_text(encoding='utf-8'))
                sensor_samples=[s for s in raw.get('samples',[]) if s.get('media_id')==v['id']]
            report.update(telemetry_available=bool(sensor_samples),telemetry=e.get('telemetry'),sensor_samples=sensor_samples,field_answers=e['evidence'].get('answers',{}),field_occurrences=e['evidence'].get('occurrences',[]))
            for o in e['evidence'].get('occurrences',[]):
                report['occurrences'].append(dict(seconds=o.get('seconds'),kind='field_occurrence',label=o.get('description','Ocorrência'),segment_candidate=e.get('segment_number'),position_m=None,position_confidence='unlocated',notes='Registro do operador',first_block=o.get('first_block'),last_block=o.get('last_block')))

            from .assisted_review import attach_scan
            videos.append(attach_scan(state,report,e['id']))
        results.append(dict(execution=dict(id=e['id'],mission_id=key,received_at=e['received_at'],capture_date_reported=e['evidence']['captured_at'],note=e['evidence'].get('note',''),origin='field_app',revision=saved['revision']),videos=videos))
    context=[f for f in base['geojson']['features'] if f['geometry']['type']=='LineString' or (f['geometry']['type']=='Polygon' and f['properties'].get('source_layer_id')=='edificacoes-contornos')]
    context=connected_context(base,legs,context)
    return dict(schema='tactile-route-analysis/1',mission=m,legs=legs,planning_issues=[],context=context,executions=results,can_apply=False,runtime_tokens=0)


def learned_candidates(state,sha):
    from .junction_learning import load_model,folder
    model=load_model(state);file=folder(state)/'scans'/(sha+'.json')
    if not model or not file.exists():return []
    data=json.loads(file.read_text(encoding='utf-8'))
    return data.get('candidates',[]) if data.get('model_revision')==model['revision'] else []


def analyze_route(legs,run,media,review,floor,learned=None):
    from .geometry_evidence import measured_chain, proposed_chain
    duration=media['metadata']['duration_seconds'];blocks=run.get('blocks',[]) if run else []
    scale=review.get('scale') or dict(tile_cm=run['settings']['tile_cm'] if run else None,joint_mm=None,source='analysis_setting' if run else 'unknown')
    tile=scale.get('tile_cm');gap=scale.get('joint_mm')
    alerts=[dict(seconds=b['start_seconds'],count=b['counts']['alerta'],block_id=b['id'],review=review.get('alerts',{}).get(b['id']),depth_candidate=b.get('pad',{}).get('rows') if not b.get('pad',{}).get('vertical_clipped',True) and (b.get('pad',{}).get('grid_strength') or [0,0])[-1]>=8 else None) for b in blocks if b['counts']['alerta']]
    validations=[];rows=[];bounds=[review.get('start',{}).get('seconds',0.)]
    route_end=review.get('finish',{}).get('seconds',duration)
    from .boundary_alignment import associate_boundaries,consistency_warnings
    assignments=associate_boundaries(legs,blocks,alerts+(learned or []),review,bounds[0],route_end)
    for i,leg in enumerate(legs[:-1]):
        saved=review.get('boundaries',{}).get(str(i))
        assignment=assignments[i];candidate=assignment['seconds']
        bounds.append(candidate)
        validations.append(dict(id=f'boundary-{i}',kind='boundary',index=i,seconds=candidate,status='confirmed' if saved else 'pending',confidence='human_reviewed' if saved else 'low',title=f"Junção {leg['number']} → {legs[i+1]['number']}",reason=('Sem alerta visual suficiente: instante interpolado, ainda não detectado na imagem. ' if assignment['source']=='map_guided_interpolation' else '')+'Confirme o centro da junção. As marcas humanas ancoram a sequência; proporções do mapa ajudam a associar os alertas, mas não são medidas do vídeo.',evidence=assignment['source']))
        turn=review.get('turns',{}).get(str(i))
        validations.append(dict(id=f'turn-{i}',kind='turn',index=i,seconds=turn['seconds'] if turn else candidate,status='confirmed' if turn else 'pending',confidence='human_reviewed' if turn else 'unknown',title=f"Ângulo da curva {leg['number']} → {legs[i+1]['number']}",reason='Medir pela imagem retificada de uma placa quadrada. Nenhum ângulo é copiado do mapa.',measurement=turn['measurement'] if turn else None))
    bounds.append(route_end)
    if any(b<=a for a,b in zip(bounds,bounds[1:])):raise ValueError('Marcas das junções fora de ordem; corrija os instantes.')
    for a in alerts:
        validations.append(dict(id='alert-'+a['block_id'],kind='alert',alert_id=a['block_id'],seconds=a['review']['seconds'] if a['review'] else a['seconds'],status='confirmed' if a['review'] else 'pending',confidence='human_reviewed' if a['review'] else 'low',title=f"Conjunto de alerta · {a['seconds']:.1f} s",reason=f"{a['count']} placas detectadas no conjunto. Informe a quantidade atravessada ao longo do caminho, não o total lado a lado.",crossed_tiles=a['review']['crossed_tiles'] if a['review'] else a['depth_candidate'],depth_source='human_video_review' if a['review'] else 'visual_grid_candidate' if a['depth_candidate'] is not None else 'unknown'))
    zones=review.get('scale_zones',[])
    def size_at(t):return next((z['tile_cm'] for z in zones if z['seconds']<=t<z['end_seconds']),tile)
    def mean_size(a,b):
        if b<=a:return size_at(a)
        cuts=sorted({a,b,*[t for z in zones for t in (z['seconds'],z['end_seconds']) if a<t<b]})
        return sum((y-x)*size_at((x+y)/2) for x,y in zip(cuts,cuts[1:]))/(b-a)
    for i,leg in enumerate(legs):
        start,end=bounds[i:i+2];counts={'direcional':0.,'alerta':0.,'indeterminado':0.};uncertain=False;directional_m=0.
        for b in blocks:
            a,z=b['start_seconds'],b['end_seconds'];overlap=max(0,min(z,end)-max(a,start))
            weight=overlap/(z-a) if z>a else float(start<=a<end or (i==len(legs)-1 and a==end))
            if 0<weight<1:uncertain=True
            for k in counts:counts[k]+=weight*b['counts'][k]
            if tile:directional_m+=weight*b['counts']['direcional']*mean_size(max(start,a),min(end,z))/100
        saved_segment=review.get('segments',{}).get(str(i),{});old_interval=saved_segment.get('interval_seconds')
        review_stale=bool(old_interval and any(abs(x-y)>.001 for x,y in zip(old_interval,[start,end])))
        corrected=saved_segment.get('counts') if not review_stale else None
        if corrected is not None:counts=corrected
        nominal=(counts['direcional']*mean_size(start,end)/100 if corrected else directional_m) if (run or corrected) and tile else None
        crossed=0.;alert_m=0.;missing=[];depth_inferred=[]
        for alert in alerts:
            t=alert['review']['seconds'] if alert['review'] else alert['seconds']
            # Center-to-center limits: split an alert at an internal segment boundary.
            weight=.5 if (i>0 and abs(t-start)<.001) or (i<len(legs)-1 and abs(t-end)<.001) else float(start<=t<=end)
            if not weight:continue
            if alert['review'] is not None:
                crossed+=weight*alert['review']['crossed_tiles'];alert_m+=weight*alert['review']['crossed_tiles']*(size_at(t) or 0)/100
            elif alert['depth_candidate'] is not None:
                crossed+=weight*alert['depth_candidate'];alert_m+=weight*alert['depth_candidate']*(size_at(t) or 0)/100;depth_inferred.append(alert['block_id'])
            else:missing.append(alert['block_id'])
        path_tiles=counts['direcional']+crossed
        length=((nominal or 0)+alert_m+max(0,path_tiles-1)*(gap or 0)/1000) if (run or corrected) and tile and not missing else None
        rows.append(dict(leg,tile_sizes_cm=sorted({size_at(start),*[z['tile_cm'] for z in zones if z['seconds']<end and z['end_seconds']>start]}) if tile else [],mixed_scale_estimation=bool(zones),review_stale=review_stale,interval_seconds=[start,end],estimated_counts={k:round(v,2) for k,v in counts.items()} if (run or corrected) else None,directional_nominal_m=round(nominal,3) if nominal is not None else None,estimated_length_m=round(length,3) if length is not None else None,alert_crossed_tiles=round(crossed,2),unmeasured_alerts=missing,inferred_alert_depths=depth_inferred,joints_included=gap is not None,confidence='low',boundary_confirmed=(i==0 or str(i-1) in review.get('boundaries',{})) and (i==len(legs)-1 or str(i) in review.get('boundaries',{})),counts_split_at_boundary=uncertain,angle_source=review.get('turns',{}).get(str(i-1),{}).get('source','unknown'),length_source='video_counts_and_confirmed_alert_depth',proposal_coordinates=None))
    validations.insert(0,dict(id='coverage',kind='coverage',seconds=0,status='confirmed' if review.get('coverage') else 'pending',confidence='human_reviewed' if review.get('coverage') else 'low',title='Cobertura do percurso',reason='Confira início, fim e trechos sem observação. Contagem incompleta não fornece comprimento completo.',value=review.get('coverage')))
    if run is None:validations.insert(0,dict(id='analysis',kind='analysis',status='pending',confidence='low',title='Contagem indisponível',reason='Processe o vídeo ou confira sua nitidez antes de estimar comprimentos.'))
    if not legs:validations.insert(0,dict(id='route',kind='route',status='pending',confidence='low',title='Definir sequência do percurso',reason='Identifique os segmentos; as medidas serão obtidas do vídeo.'))
    occurrences=[];turns=[]
    if floor:
        for t,r in {r['seconds']:r for r in floor['review']['observations']}.items():
            hit=next((s for s in rows if s['interval_seconds'][0]<=t<=s['interval_seconds'][1]),None)
            for flag in r['conditions']:occurrences.append(dict(seconds=t,kind=flag,label=floor['conditions'][flag],segment_candidate=hit['number'] if hit else None,position_m=None,position_confidence='unlocated',notes=r['notes']))
            if r.get('measurement') and r['measurement'].get('kind')=='turn':turns.append(dict(seconds=t,measurement=r['measurement']))
    reconstruction=proposed_chain(rows,review.get('turns',{}),review.get('start'))
    for q in validations:
        if q['id'] in review.get('decisions',{}):q['status']=review['decisions'][q['id']]
    for proposal in review.get('topology_proposals',[]):
        proposal['segments']=[dict(segment_id=rows[i]['segment_id'],number=rows[i]['number']) for i in proposal['indices'] if i<len(rows)]
    result=dict(boundary_algorithm='anchored-monotonic-v1',boundary_assignment=assignments,consistency_warnings=consistency_warnings(rows),scale=scale,reconstruction=reconstruction,validations=validations,analyzed_interval_seconds=[t/1000 for t in run['settings']['interval_ms']] if run and run['settings'].get('interval_ms') else None,partial_sketch_closure_m=reconstruction['closure_error_m'],video=media,run_id=run['run_id'] if run else None,counts=run['counts'] if run else None,rows=rows,alerts=alerts,questions=[q for q in validations if q['status']=='pending'],occurrences=occurrences,turn_measurements=turns,overall=floor['review'].get('overall') if floor else None,automatic_material=floor['automatic']['suggested_material'] if floor and floor.get('automatic') else None,telemetry_available=False,geometry_review=review,limitations=['Proposta completa: vídeo e hipóteses do mapa identificadas para preencher lacunas.','Placas de alerta entram na contagem total; sua extensão usa a profundidade atravessada confirmada no vídeo.','Juntas só são acrescentadas quando informadas; lacunas e cobertura incompleta não recebem correções arbitrárias.','Direção inicial tomada do mapa. Fechamento distribuído é ajuste da proposta, não medida; exige aprovação.'])
    from .assisted_review import enrich
    return enrich(result,review,run)


def save_geometry_review(state,key,req):
    from .geometry_evidence import apply_review
    from .video import atomic_json
    import cv2,numpy as np
    filming=next((e for e in state.filming.summary()['executions'] if e['id']==key),None)
    if filming:
        mission=next(m for m in state.filming.summary()['missions'] if m['id']==filming['mission_id'])
        media=next((v for v in filming['media'] if v['sha256']==req.get('video')),None)
        require(media is not None,'Vídeo não pertence à execução.')
        path=state.uploads/media['upload'];duration=media['metadata']['duration_seconds']
    else:
        e=state.missions.detail('execution',key);mission=state.missions.detail('mission',e['evidence']['mission_id'])
        media=next((v for v in e['media'] if v['kind']=='video' and v['sha256']==req.get('video')),None);require(media is not None,'Vídeo não pertence à execução.')
        path,_=state.missions.media_file(key,media['id']);duration=media.get('duration_s')
    if req.get('kind')=='conformity_review':
        from .conformity import validate
        report=build_report(state,mission['id']);v=next(v for x in report['executions'] if x['execution']['id']==key for v in x['videos'] if v['video']['sha256']==req.get('video'))
        case=next((c for c in v['conformity']['cases'] if c['id']==req.get('case_id')),None)
        require(case is not None,'Verificação não pertence a este vídeo.')
        req['_validated_conformity']=validate(req,case,duration)
    # Save independent automatic baseline once per review attempt, never human labels.
    from .review_baseline import ensure_baseline
    ensure_baseline(state,key,mission,media,req)
    if req.get('kind')=='decision' and str(req.get('validation_id','')).startswith('boundary-'):
        report=build_report(state,mission['id']);video_report=next(v for x in report['executions'] if x['execution']['id']==key for v in x['videos'] if v['video']['sha256']==req.get('video'))
        q=next((q for q in video_report['validations'] if q['id']==req['validation_id']),None)
        require(q is not None,'Junção não pertence à análise.');req['rejected_seconds']=q['seconds']
    if req.get('kind')=='turn':
        source=state.floor.prepare(path);frame=state.floor.frame(source['id'],req.get('seconds'))
        im=cv2.imdecode(np.frombuffer(frame.read_bytes(),np.uint8),cv2.IMREAD_COLOR);points=np.asarray(req.get('points'),dtype=float)
        require(points.shape==(8,2) and np.isfinite(points).all() and np.all(points>=0) and np.all(points[:,0]<im.shape[1]) and np.all(points[:,1]<im.shape[0]),'Marcações fora da imagem.')
    if req.get('kind') in ('alert','segment','studio_segment'):
        report=build_report(state,mission['id']);v=next(v for x in report['executions'] if x['execution']['id']==key for v in x['videos'] if v['video']['sha256']==req.get('video'))
        if req['kind']=='alert':require(any(a['block_id']==req.get('alert_id') for a in v['alerts']),'Alerta não pertence à análise.')
        else:
            i=req.get('index');require(type(i) is int and 0<=i<len(v['rows']),'Segmento inválido.')
            req['interval_seconds']=v['rows'][i]['interval_seconds']
            for alert in req.get('alert_depths',[]):require(any(a['block_id']==alert.get('alert_id') for a in v['alerts']),'Alerta não pertence à análise.')
    if filming:
        result=state.filming.geometry_review(key,req)
        from .occurrence_detector import save_feedback
        save_feedback(state,req,path,key)
        if req.get('kind')=='reset_review':
            from .review_baseline import retire_feedback
            retire_feedback(state,key,media['sha256'],req.get('_review_epoch'))
        if req.get('kind') in ('boundary','boundary_batch','angle','turn','decision','segment','start','finish','reset_review','undo','redo','studio_junction','studio_segment'):
            from .junction_learning import queue_training
            queue_training(state)
        return result
    folder=state.root/'route-reviews';folder.mkdir(exist_ok=True);file=folder/(key+'.json')
    with state.lock:
        data=json.loads(file.read_text(encoding='utf-8')) if file.exists() else dict(revision=0,videos={},history=[])
        require(req.get('revision')==data['revision'],'Validações mudaram; recarregue.')
        before=data['videos'].get(media['sha256'],{})
        after=apply_review(before,req,duration,len(mission['segments']),mission.get('revision',0))
        data['history'].append(dict(video=media['sha256'],previous=before));data['videos'][media['sha256']]=after;data['revision']+=1;atomic_json(file,data)
        from .occurrence_detector import save_feedback
        save_feedback(state,req,path,key)
        if req.get('kind')=='reset_review':
            from .review_baseline import retire_feedback
            retire_feedback(state,key,media['sha256'],req.get('_review_epoch'))
        if req.get('kind') in ('boundary','boundary_batch','angle','turn','decision','segment','start','finish','reset_review','undo','redo','studio_junction','studio_segment'):
            from .junction_learning import queue_training
            queue_training(state)
        return data


def route_frame(state,req):
    key=req.get('execution_id');sha=req.get('video');seconds=req.get('seconds')
    film=next((e for e in state.filming.summary()['executions'] if e['id']==key),None)
    if film:
        media=next((m for m in film['media'] if m['sha256']==sha),None);require(media is not None,'Vídeo não pertence à execução.');path=state.uploads/media['upload']
    else:
        e=state.missions.detail('execution',key);media=next((m for m in e['media'] if m['sha256']==sha and m['kind']=='video'),None);require(media is not None,'Vídeo não pertence à execução.');path,_=state.missions.media_file(key,media['id'])
    if film:
        mission=next(m for m in state.filming.summary()['missions'] if m['id']==film['mission_id'])
        review=film.get('geometry_reviews',{}).get(sha,{})
    else:
        mission=state.missions.detail('mission',e['evidence']['mission_id']);review_file=state.root/'route-reviews'/(key+'.json')
        review=json.loads(review_file.read_text(encoding='utf-8')).get('videos',{}).get(sha,{}) if review_file.exists() else {}
    if review.get('route_revision')!=mission.get('revision',0):review={}
    annotation=review.get('turns',{}).get(str(req.get('boundary_index')))
    if annotation and req.get('prefer_saved_annotation'):seconds=annotation['seconds']
    source=state.floor.prepare(path);frame=state.floor.frame(source['id'],seconds)
    result=dict(video=source['id'],review_epoch=review.get('review_epoch'),seconds=seconds,url=f"/floor-frame/{source['id']}?seconds={seconds}")
    if req.get('suggest'):
        from .video_turn import suggest_turn
        if req.get('corners'):result['suggestion']=suggest_turn(frame,req['corners'])
        else:
            candidates=[];attempts=[]
            duration=media.get('metadata',{}).get('duration_seconds') or media.get('duration_s') or seconds+4
            for offset in (-3,-2,-1,-.5,0,.5,1,2,3):
                t=max(0,min(duration-.01,seconds+offset))
                candidate=suggest_turn(state.floor.frame(source['id'],t));attempts.append(dict(seconds=t,confidence=candidate['confidence']))
                if candidate.get('measurement'):candidates.append((t,candidate))
            if candidates:
                best=max(candidates,key=lambda c:sum(abs(c[1]['measurement']['signed_turn_deg']-v[1]['measurement']['signed_turn_deg'])<12 for v in candidates))
                support=sum(abs(best[1]['measurement']['signed_turn_deg']-v[1]['measurement']['signed_turn_deg'])<12 for v in candidates)
                result['suggestion']=best[1];result['seconds']=best[0];result['url']=f"/floor-frame/{source['id']}?seconds={best[0]}"
                result['suggestion'].update(supporting_frames=support,attempts=attempts)
                result['suggestion']['reason']=f'{support} de {len(attempts)} quadros próximos sustentam esta hipótese. '+result['suggestion']['reason']
            else:result['suggestion']=dict(points=[],confidence='insufficient',attempts=attempts,reason='Nove quadros antes e depois examinados; sem referência plana estável. O croqui usa a hipótese do mapa, identificada como tal.')
    if req.get('suggest'):
        duration=media.get('metadata',{}).get('duration_seconds') or media.get('duration_s') or seconds+4
        from .video_turn import suggest_centerlines
        if result.get('suggestion',{}).get('measurement'):
            result['centerlines']=suggest_centerlines(state.floor.frame(source['id'],result['seconds']))
        else:
            line_candidates=[]
            for offset in (-2,-1,-.5,0,.5,1,2):
                t=max(0,min(duration-.01,seconds+offset)) if not req.get('corners') else seconds
                lines=suggest_centerlines(state.floor.frame(source['id'],t))
                if lines:line_candidates.append((t,lines))
            if line_candidates:
                def support(c):return sum(abs(c[1]['projected_angle_deg']-v[1]['projected_angle_deg'])<15 for v in line_candidates)
                t,lines=max(line_candidates,key=lambda c:(support(c),-abs(c[0]-seconds)))
                lines['support_frames']=support((t,lines));lines['examined_frames']=len(line_candidates)
                result.update(centerlines=lines,seconds=t,url=f"/floor-frame/{source['id']}?seconds={t}")
            else:result['centerlines']=None
    if req.get('suggest'):
        from .junction_learning import propose_near
        result['learning']=propose_near(state,sha,seconds,source['video']['duration_seconds'])
        if result.get('centerlines') and 'angle_bias_deg' in result['learning']:
            result['learning']['suggested_angle_deg']=round((result['centerlines']['projected_angle_deg']+result['learning']['angle_bias_deg']+180)%360-180,1)
    if annotation:
        measurement=annotation['measurement'];lines=measurement.get('lines') or []
        if not lines and len(measurement.get('points',[]))==8:
            import cv2,numpy as np
            im=cv2.imdecode(np.fromfile(str(frame),np.uint8),cv2.IMREAD_COLOR)
            lines=[[p[0]/im.shape[1],p[1]/im.shape[0]] for p in measurement['points'][4:]]
        result['annotation']=dict(angle_deg=measurement['signed_turn_deg'],source=annotation.get('source'),seconds=annotation['seconds'],same_frame=abs(result['seconds']-annotation['seconds'])<.02,lines=lines if abs(result['seconds']-annotation['seconds'])<.02 else [])
    return result
