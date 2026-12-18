"""Deterministic local pipeline. It never imports benchmark labels or calls an API."""
import hashlib,json,time,threading
from pathlib import Path
import cv2,numpy as np
from scipy.signal import find_peaks
from . import __version__
from .video import probe,decode,file_hash,atomic_json,validate_window
from .geometry import Frames,register,choose_gate,make_strip
from .alerts import alert_groups
from .vision import count_strip,lane_center,lane_features,save_image,project,review_preview
from .calibration import compare_reference,calibration_summary
from .cache import reuse_preprocessing

ALGORITHM='shape-joints-v2.0'


def capture_quality(frames,hint=None):
    widths=[];supports=[]
    for i in np.linspace(int(len(frames)*.2),int(len(frames)*.8),min(20,len(frames)),dtype=int):
        feature=lane_features(frames[i],hint)
        if feature['support']<.15:continue
        widths.append(feature['width']);supports.append(feature['support'])
    if len(widths)<min(4,len(frames)):return {'usable':False,'reason':'Não foi possível localizar relevos longitudinais com nitidez suficiente. Centralize a faixa e filme mais perto de uma vista de cima. A cor das placas não é usada para escolher o tipo.','lane_width_normalized':None}
    width=float(np.median(widths));usable=width>=145 and np.median(supports)>=.2
    return {'usable':bool(usable),'lane_width_normalized':round(width,1),'reason':'' if usable else 'A faixa está pequena ou muito inclinada no enquadramento para este detector. Filme mais próximo de uma vista de cima e mantenha as placas maiores no quadro. Nenhum total confiável foi produzido.'}


def classify_patch(patch):
    if patch.size<50:return 'indeterminado',0.
    h,w=patch.shape[:2];roi=patch[max(0,int(h*.1)):max(1,int(h*.9))]
    gray=cv2.GaussianBlur(cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY),(0,0),1.)
    dx=cv2.Sobel(gray,cv2.CV_32F,1,0);dy=cv2.Sobel(gray,cv2.CV_32F,0,1)
    ratio=float(np.mean(np.abs(dx))/(np.mean(np.abs(dy))+1e-6))
    return ('direcional' if ratio>1.10 else 'indeterminado'),ratio


def count_options(profile,lo,hi):
    counts=[]
    for distance,prominence in [(75,10),(85,10),(95,10),(85,12)]:
        pk,_=find_peaks(profile,distance=distance,prominence=prominence)
        counts.append(1+int(((pk>lo+55)&(pk<hi-55)).sum()))
    return sorted(set(counts))


def build_gates(frames,pads,fps,hint=None):
    n=len(frames);warnings=[]
    early=next((p for p in pads if p['first_frame']<n*.25),None)
    late=next((p for p in reversed(pads) if p['last_frame']>n*.75 and p is not early),None)
    def boundary(pad,edge):
        i=pad['frame'];im=frames[i];cx,support=lane_center(im,hint);slope,intercept=pad[edge]
        # Alert dots may occupy the central sampling band. Track the nearby
        # directional strip instead of mistaking adjacent paving for the lane.
        neighbor=min(n-1,i+round(2*fps)) if edge=='top' else max(0,i-round(2*fps))
        nearby_cx,nearby_support=lane_center(frames[neighbor],hint)
        if nearby_support>support:cx,support=nearby_cx,nearby_support
        return {'frame':i,'time':i/fps,'cx':cx,'y':slope*cx+intercept,'slope':slope,'lane_support':support,'boundary':'alerta'}
    start=boundary(early,'top') if early else choose_gate(frames[0],0,fps,hint)
    end=boundary(late,'bottom') if late else choose_gate(frames[n-1],n-1,fps,hint)
    if not early or not late:warnings.append('Limites sem dois conjuntos de alerta: a faixa contada começa/termina nas juntas mostradas. Revise a cobertura; placas fora desses limites não entram.')
    if len(pads)>2:warnings.append('Mais de dois conjuntos de alerta: há transições internas. Revise classes e escopo de cada trecho.')
    step=max(1,round(2*fps));indices=range(start['frame']+step,end['frame'],step)
    gates=[start]+[choose_gate(frames[i],i,fps,hint) for i in indices]+[end]
    return gates,warnings


def analyze(video,root,segment='',tile_cm=None,fps=2.,progress=lambda *a:None,cancel=None,force=False,calibration=None,interval_ms=None,expected_duration_ms=None):
    started=time.perf_counter();video=Path(video).resolve();root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    if tile_cm is not None and not 5<=float(tile_cm)<=100:raise ValueError('Dimensão da placa deve estar entre 5 e 100 cm.')
    if fps not in (2.,4.):raise ValueError('Amostragem deve ser 2 ou 4 quadros por segundo.')
    fps=float(fps)
    progress('Verificando o arquivo',.01);meta=probe(video);digest=file_hash(video)
    calibration=calibration or {};directional_hint=calibration.get('direcional');alert_hint=calibration.get('alerta')
    settings={'algorithm':ALGORITHM,'sample_fps':fps,'tile_cm':float(tile_cm) if tile_cm is not None else None,'segment':str(segment)[:80]}
    validate_window(meta,interval_ms,expected_duration_ms)
    if interval_ms is not None:settings.update(interval_ms=list(interval_ms),expected_duration_ms=expected_duration_ms)
    if calibration:settings['calibration']=calibration
    key=digest[:16]+'-'+hashlib.sha256(json.dumps(settings,sort_keys=True).encode()).hexdigest()[:8]
    directory=root/key;directory.mkdir(exist_ok=True);result_file=directory/'result.json'
    if result_file.exists() and not force:
        result=json.loads(result_file.read_text(encoding='utf-8'));result['cache_hit']=True;result['lookup_seconds']=round(time.perf_counter()-started,3);return result,directory
    cv2.setNumThreads(min(4,cv2.getNumberOfCPUs()))
    meta['sha256']=digest
    reused=reuse_preprocessing(root,directory,digest,fps,interval_ms)
    files,decoding=decode(video,directory/'frames',meta,fps,progress,cancel,interval_ms)
    frames=Frames(files)
    quality=capture_quality(frames,directional_hint)
    if not quality['usable']:raise ValueError(quality['reason'])
    if (directory/'motion.npz').exists():
        matrices=np.load(directory/'motion.npz')['matrices'];logs=json.loads((directory/'motion.json').read_text(encoding='utf-8'))
    else:
        matrices,logs=register(frames,progress,cancel);np.savez_compressed(directory/'motion.npz',matrices=np.asarray(matrices));atomic_json(directory/'motion.json',logs)
    progress('Localizando alertas e limites',.57);pads=alert_groups(frames,fps,alert_hint)
    gates,warnings=build_gates(frames,pads,fps,directional_hint)
    for kind in ['direcional','alerta']:
        for warning in calibration.get(kind,{}).get('reference',{}).get('warnings',[]):warnings.append(f'Referência de {kind}: {warning}')
    blocks=[];tiles=[];last=gates[0];skipped=[]
    for j,g1 in enumerate(gates[1:]):
        if cancel and cancel.is_set():raise InterruptedError('Processamento cancelado.')
        progress('Contando placas e preparando evidências',.62+.30*(j+1)/(len(gates)-1))
        try:strip,geometry=make_strip(frames,matrices,last,g1)
        except ValueError as exc:
            if 'insuficiente entre' in str(exc):
                skipped.append({'time':g1['time'],'reason':str(exc)});continue
            warnings.append(f"{last['time']:.1f}-{g1['time']:.1f}s: {exc}")
            blocks.append({'id':f'T{len(blocks)+1:03d}','start_seconds':last['time'],'end_seconds':g1['time'],'counts':{'direcional':0,'alerta':0,'indeterminado':0},'review_required':True,'reasons':[str(exc)],'unprocessed':True})
            last=g1;continue
        ys,profile=count_strip(strip,geometry['gates']);options=count_options(profile,ys[0],ys[-1]);reasons=[]
        if len(ys)-1 not in options:
            options=sorted(set(options+[len(ys)-1]));reasons.append('Juntas ajustadas pela regularidade do espaçamento; confirmar limites.')
        if len(options)>1:reasons.append('Número de juntas sensível ao contraste: conferir a imagem.')
        if min(last['lane_support'],g1['lane_support'])<.2:reasons.append('Relevos longitudinais pouco definidos: confira a localização da faixa.')
        blockid=f'T{len(blocks)+1:03d}';counts={'direcional':0,'alerta':0,'indeterminado':0};labels=[];centers=np.array([g[2] for g in geometry['gates']]);width=strip.shape[1]
        for k,(y0,y1) in enumerate(zip(ys,ys[1:])):
            yc=(y0+y1)/2;fraction=(yc-ys[0])/max(1,ys[-1]-ys[0]);xc=float((1-fraction)*centers[0,0]+fraction*centers[1,0])
            patch=strip[max(0,int(y0)):min(strip.shape[0],int(y1)),max(0,int(xc-65)):min(width,int(xc+65))]
            kind,anisotropy=classify_patch(patch);counts[kind]+=1
            reasons.extend(r for r in compare_reference(patch,directional_hint) if r not in reasons)
            candidates=[]
            for offset,T in enumerate(geometry['source_to_strip']):
                point=project(np.linalg.inv(T),[[xc,yc]])[0];candidates.append((abs(point[1]-frames[0].shape[0]*.5),offset,point))
            _,offset,point=min(candidates,key=lambda x:x[0]);fi=geometry['start_frame']+offset
            tid=f'C{len(tiles)+1:04d}';tiles.append({'id':tid,'block':blockid,'type':kind,'time_seconds':fi/fps,'frame':fi,'evidence':f'frames/{files[fi].name}','source_center':point.tolist(),'anisotropy':round(anisotropy,3),'length_m':float(tile_cm)/100 if kind=='direcional' and tile_cm is not None else None})
            labels.append((tid,yc,kind))
        preview=review_preview(strip,ys,labels)
        if counts['indeterminado']:reasons.append('Uma ou mais placas sem evidência suficiente de relevo direcional.')
        name=f'previews/{blockid}.jpg';save_image(directory/name,preview)
        blocks.append({'id':blockid,'start_seconds':last['time'],'end_seconds':g1['time'],'counts':counts,'candidate_tiles':len(ys)-1,'count_sensitivity':options,'review_required':bool(reasons),'reasons':reasons,'preview':name,'preview_orientation':'source','boundaries':ys,'geometry':geometry})
        last=g1
    alerts=[]
    for i,pad in enumerate(pads):
        image=frames[pad['frame']].copy();x,y,w,h=pad['bbox'];crop=image[y:y+h,x:x+w].copy()
        for xx in pad['vertical_joints']:cv2.line(crop,(xx,0),(xx,h-1),(20,180,240),2)
        for yy in pad['horizontal_joints']:cv2.line(crop,(0,yy),(w-1,yy),(20,180,240),2)
        name=f'previews/A{i+1:03d}.jpg';save_image(directory/name,crop)
        reasons=compare_reference(crop,alert_hint)
        if pad['clipped']:reasons.append('Conjunto parcialmente cortado pelo enquadramento.')
        if pad['dots']<8:reasons.append('Poucos relevos circulares reconhecíveis; confirmar se é alerta.')
        kind='alerta' if pad['dots']>=8 else 'indeterminado'
        alerts.append({'id':f'A{i+1:03d}','start_seconds':pad['time'],'end_seconds':pad['time'],'counts':{'direcional':0,'alerta':pad['count'] if kind=='alerta' else 0,'indeterminado':pad['count'] if kind=='indeterminado' else 0},'review_required':bool(reasons),'reasons':reasons,'preview':name,'pad':pad})
    if skipped:warnings.append('Há paradas ou movimentos fora do avanço esperado. Confira os limites e possíveis retornos; contagens repetidas não são garantidas nesses casos.')
    if not blocks:raise ValueError('Não foi possível formar uma faixa contínua. Filme centralizando o piso e avançando em um único sentido.')
    allblocks=blocks+alerts;counts={kind:sum(b['counts'][kind] for b in allblocks) for kind in ('direcional','alerta','indeterminado')}
    result={'schema_version':'1.0','app_version':__version__,'algorithm':ALGORITHM,'run_id':key,'settings':settings,'video':meta,'decoding':decoding,'status':'revisao_necessaria' if warnings or any(b['review_required'] for b in allblocks) else 'estimativa_automatica','counts':counts,'directional_nominal_m':round(counts['direcional']*float(tile_cm)/100,2) if tile_cm is not None else None,'coverage_complete':not any(b.get('unprocessed') for b in blocks) and all(g.get('boundary')=='alerta' for g in [gates[0],gates[-1]]),'blocks':allblocks,'tiles':tiles,'warnings':warnings,'motion_summary':{'pairs':len(logs),'unreliable':sum(not v['reliable'] for v in logs)},'cache_hit':False,'processing_seconds':round(time.perf_counter()-started,3),'runtime_tokens':0,'api_calls':0,'limitations':['Protótipo para faixa central, juntas visíveis e avanço contínuo. Localização e tipos usam formas e contraste local em tons de cinza, sem uma cor obrigatória. Cores e materiais reais ainda precisam de validação em mais segmentos.','Não valida desgaste, fissuras, contraste normativo ou segurança.','Placas cortadas, retornos, bifurcações, vegetação e desfoque podem causar omissões ou duplicações.','O número de relevos de uma placa não define um subtipo de direcional.']}
    result['capture_quality']=quality
    result['calibration_summary']=calibration_summary(calibration)
    result['preprocessing_reused_from']=reused
    if interval_ms is not None:
        offset=interval_ms[0]/1000
        result['analysis_window']=dict(start_ms=interval_ms[0],end_ms=interval_ms[1],clock='media_elapsed_ms',source_duration_seconds=meta['duration_seconds'],duration_seconds=(interval_ms[1]-interval_ms[0])/1000)
        if interval_ms[1]>meta['duration_seconds']*1000:result['warnings'].append('Fim declarado ultrapassa o arquivo em até 250 ms; não foram inventados quadros para completar esse intervalo.')
        for tile in result['tiles']:
            tile['segment_time_seconds']=tile['time_seconds'];tile['time_seconds']+=offset;tile['source_time_seconds']=tile['time_seconds']
        for block in result['blocks']:
            block['segment_start_seconds']=block['start_seconds'];block['segment_end_seconds']=block['end_seconds']
            block['start_seconds']+=offset;block['end_seconds']+=offset
    atomic_json(result_file,result)
    atomic_json(directory/'gates.json',gates)
    progress('Concluído',1.)
    return result,directory
