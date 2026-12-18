"""Evidence-scoped NBR 16537:2024 pilot. Deterministic, local, never global certification."""
import hashlib,json,math,time
from .surrounding_floor import require
VERSION='nbr16537-2024-pilot-v1'
STATES={'not_evaluated':'Não avaliado','suspected':'Indício de não conformidade','conforming':'Conforme no item avaliado','nonconforming':'Não conforme no item avaliado','not_applicable':'Não aplicável'}
REFERENCES={
 'continuity':dict(clauses=['7.3.2','7.8.1'],page=34,description='Verificar orientação do percurso; continuidade e linearidade na faixa livre quando se tratar de calçada. A aplicação depende do contexto.'),
 'junction':dict(clauses=['7.4.2','7.4.3','7.4.4','7.4.5'],page=36,description='Distinguir curva simples, encontro de três ou quatro faixas e divisão apenas cadastral; verificar necessidade e arranjo do alerta.'),
 'interference':dict(clauses=['7.2 b','7.3.3'],page=33,description='Verificar prejuízo à percepção do relevo ou ao deslocamento orientado. A existência de uma tampa ou de água, isoladamente, não reprova o item.')}

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:24]
def finite(v,lo,hi):return type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi

def validate(req,case,duration):
    require(req.get('signature')==case['signature'],'As evidências mudaram; reabra esta verificação.')
    f=req.get('facts');require(isinstance(f,dict),'Informe as observações.')
    enums={'applicability':{'unknown','yes','no'},'context':{'unknown','sidewalk','guidance'},'continuity':{'unknown','yes','no'},'junction_type':{'unknown','two','three','four','boundary_only'},'alert_present':{'unknown','yes','no'},'layout_matches':{'unknown','yes','no'},'impact':{'unknown','yes','no'}}
    numeric={'evidence_seconds':(0,duration),'signed_turn_deg':(-180,180),'angle_error_deg':(0,45),'width_cm':(5,200),'alert_span_cm':(0,300),'measurement_error_cm':(0,30)}
    bools={'evidence_complete','geometry_checked','dimensions_checked'}
    require(set(f)<=set(enums)|set(numeric)|bools|{'notes'},'Campo desconhecido.')
    for k,val in f.items():
        if k in enums:require(val in enums[k],'Opção inválida: '+k)
        elif k in numeric:require(val is None or finite(val,*numeric[k]),'Medida inválida: '+k)
        elif k in bools:require(type(val) is bool,'Confirmação inválida.')
        else:require(isinstance(val,str) and len(val)<=3000,'Observação muito longa.')
    if f.get('applicability')=='no' or f.get('junction_type')=='boundary_only' or f.get('impact') in ('yes','no') or f.get('continuity')=='no':require(bool(f.get('notes','').strip()),'Explique a conclusão ou a não aplicabilidade.')
    return dict(facts=f,signature=case['signature'],reviewed_at=time.time(),ruleset=VERSION)

def evaluate_case(c,f):
    pending=[];status='not_evaluated';reason='Faltam observações para avaliar este requisito.';measures={}
    if f.get('applicability')=='no':return 'not_applicable','Não aplicabilidade justificada pelo revisor.',[],measures
    if f.get('applicability')!='yes':pending.append('Confirmar que o requisito se aplica a este local.')
    if not f.get('evidence_complete'):pending.append('Conferir se o trecho/arranjo inteiro está visível e foi examinado.')
    if f.get('evidence_seconds') is None:pending.append('Associar um quadro representativo à observação.')
    if c['kind']=='continuity':
        if f.get('context') not in ('sidewalk','guidance'):pending.append('Informar se é calçada ou outro percurso com necessidade de orientação tátil.')
        answer=f.get('continuity','unknown')
        if answer=='unknown':pending.append('Confirmar se há continuidade funcional do direcionamento.')
        if answer=='no':status='suspected';reason='Revisor observou interrupção do direcionamento; conferir aplicabilidade e cobertura.'
        elif c['candidate_occurrences']:status='suspected';reason='Há ocorrências associadas ao trecho; não demonstram sozinhas uma interrupção.'
        if not pending:status='conforming' if answer=='yes' else 'nonconforming';reason='Continuidade funcional '+('confirmada' if answer=='yes' else 'comprometida')+' pelo revisor no intervalo registrado.'
    elif c['kind']=='interference':
        impact=f.get('impact','unknown')
        if impact=='unknown':pending.append('Confirmar se esta ocorrência prejudica a percepção do piso ou o deslocamento orientado.')
        status='suspected';reason='Ocorrência visual a avaliar; sua presença não equivale a descumprimento.'
        if not pending:status='nonconforming' if impact=='yes' else 'conforming';reason='Revisor '+('confirmou interferência' if impact=='yes' else 'não constatou interferência')+' nesta ocorrência. Não avalia atrito, altura de relevo ou LRV.'
    else:
        typ=f.get('junction_type','unknown')
        if typ=='boundary_only':return 'not_applicable','Revisor confirmou divisão cadastral, sem junção física a avaliar neste item.',[],measures
        if typ=='unknown':pending.append('Identificar curva simples ou encontro de três/quatro faixas, incluindo ramais não percorridos.')
        required=None;factor=None
        if typ in ('three','four'):required=True;factor=3
        if typ=='two':
            turn=f.get('signed_turn_deg')
            if turn is None:turn=c.get('observed_turn_deg')
            err=f.get('angle_error_deg')
            if turn is None:pending.append('Medir/confirmar o ângulo pelo vídeo; direção do mapa não serve como medida.')
            if err is None:pending.append('Informar a incerteza estimada do ângulo.')
            if not f.get('geometry_checked'):pending.append('Conferir o ângulo no chão, considerando a perspectiva da imagem.')
            if turn is not None and err is not None:
                theta=180-abs(turn);lo=max(0,theta-err);hi=min(180,theta+err);measures.update(signed_turn_deg=turn,norm_angle_deg=theta,norm_angle_range_deg=[lo,hi])
                if lo>150:required=False
                elif lo>=90 and hi<=150:required=True;factor=2
                else:pending.append('Faixa angular cruza um limite normativo ou está fora das situações codificadas: conferir tecnicamente.')
        measures['alert_required']=required
        if required:
            presence=f.get('alert_present','unknown')
            if presence=='unknown':pending.append('Confirmar presença do alerta na junção inteira.')
            elif presence=='no':status='suspected';reason='Alerta necessário nesta configuração, mas informado como ausente.'
            else:
                width=f.get('width_cm');span=f.get('alert_span_cm');err=f.get('measurement_error_cm');layout=f.get('layout_matches','unknown')
                if width is None or span is None or err is None:pending.append('Informar largura direcional, dimensão do alerta e incerteza das medidas.')
                if layout=='unknown':pending.append('Conferir desenho, alinhamento e orientação conforme a figura aplicável.')
                if not f.get('dimensions_checked'):pending.append('Confirmar as medidas e sua correspondência com a figura da norma.')
                if width is not None and span is not None and err is not None:
                    expected=min(factor*width,90) if factor==3 else factor*width
                    expected_error=factor*err;compatible=abs(span-expected)<=err+expected_error
                    measures.update(expected_alert_cm=expected,observed_alert_cm=span,measurement_error_cm=err,dimension_compatible=compatible,dimension_rule='triple_capped_90' if factor==3 else 'double')
                    if factor==3 and span-err<=90<span+err:pending.append('Incerteza da dimensão cruza o limite máximo de 90 cm.')
                    if not compatible or (factor==3 and span-err>90):status='suspected';reason='Dimensão observada incompatível com a referência normativa, considerando a incerteza informada.'
                if layout=='no':status='suspected';reason='Arranjo informado como incompatível com a figura normativa.'
            if not pending:
                bad=presence=='no' or f.get('layout_matches')=='no' or measures.get('dimension_compatible') is False or (factor==3 and f.get('alert_span_cm',0)-f.get('measurement_error_cm',0)>90)
                status='nonconforming' if bad else 'conforming';reason='Arranjo de alerta '+('não atende' if bad else 'foi conferido como compatível com')+' o requisito, segundo evidências e observações do revisor.'
        elif required is False and not pending:status='conforming';reason='Nesta curva simples o requisito não exige alerta. Não conclui sobre outros aspectos da sinalização.'
    return status,reason,pending,measures

def build(video):
    r=video['geometry_review'];rows=video['rows'];sha=video['video']['sha256'];cases=[]
    occurrences=[q for q in video['validations'] if q['kind']=='occurrence' and q.get('status')!='rejected' and q.get('category')!='normal']
    def add(ident,kind,index,title,seconds,end,evidence,turn=None):
        signature=digest(dict(version=VERSION,epoch=r.get('review_epoch'),route_revision=r.get('route_revision'),sha=sha,evidence=evidence,scale=video.get('scale'),zones=r.get('scale_zones'),topology=r.get('topology_proposals')))
        saved=r.get('conformity',{}).get(ident,{});stale=bool(saved and saved.get('signature')!=signature);facts=saved.get('facts',{}) if not stale else {}
        c=dict(id=ident,kind=kind,index=index,title=title,seconds=seconds,end_seconds=end,signature=signature,reference=dict(standard='ABNT NBR 16537:2024',**REFERENCES[kind]),evidence=evidence,video=sha,observed_turn_deg=turn,facts=facts,previous_facts=saved.get('facts',{}) if stale else None,stale=stale,candidate_occurrences=[e for e in evidence if e['type']=='occurrence'])
        status,reason,pending,measures=evaluate_case(c,facts)
        if stale:pending.insert(0,'Evidências alteradas: conferir novamente a conclusão anterior.')
        c.update(status=status,status_label=STATES[status],reason=reason,pending=pending,measures=measures,reviewed_at=saved.get('reviewed_at') if not stale else None)
        if kind=='junction':
            clause={'three':'7.4.4','four':'7.4.5'}.get(facts.get('junction_type'))
            if facts.get('junction_type')=='two' and measures.get('alert_required') is not None:clause='7.4.3' if measures['alert_required'] else '7.4.2'
            if clause:c['reference']['clauses']=[clause]
        elif kind=='continuity' and facts.get('context')=='sidewalk':c['reference']['clauses']=['7.8.1']
        if facts.get('evidence_seconds') is not None:c['evidence'].append(dict(type='human_frame',seconds=facts['evidence_seconds'],source='reviewer',note=facts.get('notes','')))
        cases.append(c)
    for i,row in enumerate(rows):
        a,b=row['interval_seconds'];ev=[dict(type='video_interval',seconds=a,end_seconds=b,source='video',boundary_confirmed=row.get('boundary_confirmed'),counts=row.get('estimated_counts'),review=r.get('segments',{}).get(str(i)))]
        ev += [dict(type='occurrence',id=q['occurrence_id'],seconds=q['seconds'],category=q.get('category'),status=q.get('status'),notes=q.get('notes','')) for q in occurrences if a<=q['seconds']<=b]
        add('continuity-'+str(i),'continuity',i,'Continuidade · segmento '+str(row['number']),a,b,ev)
    count=max(0,len(rows)-1)+(1 if video.get('reconstruction',{}).get('closed') and rows else 0)
    for i in range(count):
        closing=i==len(rows)-1;boundary=r.get('finish') if closing else r.get('boundaries',{}).get(str(i));turn=None if closing else r.get('turns',{}).get(str(i));t=(boundary or {}).get('seconds',rows[i]['interval_seconds'][1]);angle=turn.get('measurement',{}).get('signed_turn_deg') if turn else None
        ev=[dict(type='junction',seconds=t,source='human' if boundary else 'automatic_proposal',boundary=boundary,angle=turn,closing=closing)]
        ev += [dict(type='alert_candidate',seconds=a['seconds'],id=a['block_id'],count=a.get('count'),review=a.get('review')) for a in video.get('alerts',[]) if abs(a['seconds']-t)<=3]
        add('junction-'+str(i),'junction',i,('Fechamento' if closing else 'Junção')+' · '+str(rows[i]['number'])+' → '+str(rows[(i+1)%len(rows)]['number']),t,None,ev,angle)
    for q in occurrences:
        i=next((i for i,row in enumerate(rows) if row['interval_seconds'][0]<=q['seconds']<=row['interval_seconds'][1]),0)
        add('interference-'+q['occurrence_id'],'interference',i,'Interferência · '+q.get('label',q.get('title','Ocorrência')),q['seconds'],q.get('end_seconds'),[dict(type='occurrence',id=q['occurrence_id'],seconds=q['seconds'],end_seconds=q.get('end_seconds'),category=q.get('category'),status=q.get('status'),notes=q.get('notes',''))])
    counts={state:sum(c['status']==state for c in cases) for state in STATES}
    return dict(schema='tactile-conformity/1',ruleset=VERSION,standard='ABNT NBR 16537:2024',runtime_tokens=0,api_calls=0,scope='Continuidade, arranjos de junção/alerta e interferências visíveis; conclusões restritas a cada item.',excluded=['Contraste LRV','Altura dos relevos','Resistência ao escorregamento','Afastamentos e faixas laterais','Escadas, rampas, travessias e equipamentos: avaliação específica','Certificação global de acessibilidade'],overall='partial_assessment_not_certification',counts=counts,cases=cases)
