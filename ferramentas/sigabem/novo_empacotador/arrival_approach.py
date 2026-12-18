"""Versioned pre-confirmation notices from native prose and tactile continuity."""
import copy
import math
import string
from datetime import datetime
from .config import ConfigurationError, digest
from .scripting import text_hash
from .distance_narration import settings as rounding_settings, rounded

FIELDS = {'enabled','straight_template','turning_template','end_confirmation','resume_confirmation',
          'street_warning','parking_warning','vehicle_warning'}


def settings(document):
    value = document.get('guidance', {}).get('tactile_gaps')
    if value is None: return None
    if not isinstance(value,dict) or set(value)!=FIELDS or type(value['enabled']) is not bool:
        raise ConfigurationError('guidance.tactile_gaps: campos documentados obrigatórios')
    for key in FIELDS-{'enabled'}:
        text=value[key]
        if not isinstance(text,str) or not text.strip() or len(text)>1000:
            raise ConfigurationError('Texto de interrupção inválido: '+key)
        try:
            fields=[]
            for _,name,spec,conversion in string.Formatter().parse(text):
                if name is not None:
                    if spec or conversion: raise ValueError()
                    fields.append(name)
        except ValueError: raise ConfigurationError('Formato de texto de interrupção inválido')
        if set(fields)!=({'distance'} if key in ('straight_template','turning_template') else set()):
            raise ConfigurationError('Variáveis inválidas no texto: '+key)
    if value['enabled']:
        if rounding_settings(document) is None: raise ConfigurationError('Interrupções exigem arredondamento explícito')
        flags=document.get('sections',{}).get('boundaries',{})
        if flags.get('isolate_non_tactile_spans') is not True:
            raise ConfigurationError('Interrupções exigem isolamento de trechos sem piso tátil')
        if document.get('preparation',{}).get('allow_metric_guidance') is not True:
            raise ConfigurationError('Interrupções exigem orientação métrica habilitada')
    return copy.deepcopy(value)


def native_approaches(route):
    found=[]
    for entry in route['native_texts']['inventory']:
        if not entry['selected'] or entry['purpose']!='arrival_guidance': continue
        value=entry['record'].get('approach_guidance')
        if value is None: continue
        valid=isinstance(value,dict) and isinstance(value.get('text'),str) and bool(value['text'].strip())
        valid=valid and value.get('text_hash')==text_hash(value['text']) and value.get('review_status')=='approved'
        valid=valid and value.get('fact_check_status') in ('confirmed','not_applicable') and bool(value.get('reviewed_by'))
        valid=valid and value.get('delivery_stage')=='before_final_checkpoint_confirmation' and not entry['issues']
        valid=valid and entry['record'].get('review_status')=='approved' and entry['record'].get('fact_check_status') in ('confirmed','not_applicable')
        try: valid=valid and datetime.fromisoformat(value['reviewed_at']).utcoffset() is not None
        except (KeyError,ValueError,TypeError): valid=False
        if not valid: raise ConfigurationError('Aviso de aproximação sem aprovação, hash ou procedência válida: '+entry['entity_id'])
        found.append((entry,value))
    return found


def validate_placement(narrative,plan):
    sources={r['route_id']:r for r in plan['routes']}
    for story in narrative['routes']:
        route=sources[story['route_id']]; final=route['sections'][-1]['section_id']
        notices=[e for e in story['events'] if e['kind']=='arrival_approach']
        expected=native_approaches(route)
        if len(notices)!=len(expected): raise ConfigurationError('Avisos de aproximação perdidos ou duplicados')
        for event,(entry,value) in zip(notices,expected):
            if (event['text']!=value['text'] or event['evidence'].get('native_approach')!=value
                or event['evidence'].get('entity_id')!=entry['entity_id'] or event['section_id']!=final
                or event['stage']!='section_movement' or event['action_ids']):
                raise ConfigurationError('Aviso difere da fonte ou da fase de aproximação')
            following=[e for e in story['events'] if e['section_id']==final and e['action_ids']]
            if following and event['index']>=min(e['index'] for e in following):
                raise ConfigurationError('Aviso de aproximação emitido após início do trecho final')
    return True


def compose(candidate,plan,bindings=None):
    from .narrative import compose_narrative, spoken_distance, validate_narrative
    result=compose_narrative(candidate,plan,method_version='narrative/4' if bindings else 'narrative/3',departure_handoffs=bindings)
    result['method_version']='narrative/5'
    document=candidate['package']['configuration']['effective']['configuration']
    parameters=settings(document)
    sources={r['route_id']:r for r in plan['routes']}
    raw_routes={r['id']:r for pair in candidate['package']['pairs'] for r in pair['routes']}
    for story in result['routes']:
        route=sources[story['route_id']]; events=story['events']; final=route['sections'][-1]
        def notice(kind,text,section,offset,evidence):
            return {'kind':kind,'text':text,'text_sha256':text_hash(text),'stage':'section_movement',
                    'section_id':section['section_id'],'offset':offset,'action_ids':[],
                    'evidence':evidence,'status':'requires_review','operational':False}
        # Emit before any movement of the final section, never after its confirmation.
        additions=[]
        for entry,value in native_approaches(route):
            additions.append(notice('arrival_approach',value['text'],final,final['actions'][0].get('offset',final['actions'][0].get('start_offset')),
                {'entity_id':entry['entity_id'],'entity_revision':entry['entity_revision'],'text_revision':entry['text_revision'],
                 'purpose':'arrival_approach','scope':entry['scope'],'native_approach':copy.deepcopy(value),
                 'delivery_stage':'before_final_checkpoint_confirmation'}))
        if additions:
            index=next(i for i,e in enumerate(events) if e['section_id']==final['section_id'])
            events[index:index]=additions
        if parameters and parameters['enabled']:
            raw=raw_routes[story['route_id']]
            movements=[a for s in route['sections'] for a in s['actions'] if a['kind']=='traverse']
            movements.sort(key=lambda a:a['start_offset'])
            # A tactile mode change is itself the observable checkpoint; a graph
            # junction with no change of paving is not promoted to a landmark.
            for section in route['sections'][:-1]:
                last=next(a for a in reversed(section['actions']) if a['kind']=='traverse')
                following=next((a for a in movements if a['start_offset']==last['end_offset']),None)
                if not following: continue
                pair=(last['mode'],following['mode'])
                field='end_confirmation' if pair==('tactile_follow','metric_guidance') else 'resume_confirmation' if pair==('metric_guidance','tactile_follow') else None
                if field:
                    closing=next(e for e in events if e['section_id']==section['section_id'] and e['kind'] in ('checkpoint_pending','checkpoint_reference'))
                    if closing['kind']=='checkpoint_pending':
                        closing.update(kind='checkpoint_reference',text=parameters[field],text_sha256=text_hash(parameters[field]))
                        closing['evidence']={'tactile_boundary':{'from_mode':pair[0],'to_mode':pair[1],
                            'incoming':copy.deepcopy(last['oriented_segments'][-1]),'outgoing':copy.deepcopy(following['oriented_segments'][0]),
                            'node_id':last['end_node'],'source':'frozen_map_tactile_attribute'},'checkpoint':copy.deepcopy(section['checkpoint'])}
            transitions={t['offset']:t for t in route['transitions']}
            vehicles=raw['features']['vehicles']
            risks=[]
            for offset,step in enumerate(raw['oriented_segments']):
                sid=step['segment_id']
                if sid in vehicles['crossings']['present_segment_ids']:
                    risks.append({'offset':offset,'segment_id':sid,'type':vehicles['crossings']['types'].get(sid,'unknown')})
                if sid in vehicles['shared_circulation']['present_segment_ids']:
                    risks.append({'offset':offset,'segment_id':sid,'type':'shared'})
            i=0
            while i<len(movements):
                if movements[i]['mode']!='metric_guidance': i+=1; continue
                first=i
                while i<len(movements) and movements[i]['mode']=='metric_guidance': i+=1
                span=movements[first:i]
                if first==0 or i==len(movements) or movements[first-1]['mode']!='tactile_follow' or movements[i]['mode']!='tactile_follow': continue
                start,end=span[0]['start_offset'],span[-1]['end_offset']
                start_section=next(s for s in route['sections'] if span[0]['id'] in {a['id'] for a in s['actions']})
                end_section=next(s for s in route['sections'] if span[-1]['id'] in {a['id'] for a in s['actions']})
                if end_section['actions'][-1]['id']!=span[-1]['id']:
                    raise ConfigurationError('Retomada do piso tátil deve encerrar um trecho')
                turns=[transitions.get(k) for k in range(start,end)]
                straight=all(t and t.get('classification')=='straight' for t in turns)
                proof=route.get('narration_geometry')
                if proof:
                    # Include bends inside a native segment, and cumulative bends
                    # across otherwise small node angles. Missing geometry is not straight.
                    headings=[]
                    for item in proof['segments'][start:end]:
                        points=item['points']
                        if not points:straight=False;break
                        for a,b in zip(points,points[1:]):
                            dx=(b[0]-a[0])*math.cos(math.radians((a[1]+b[1])/2));dy=b[1]-a[1]
                            if dx or dy:headings.append(math.degrees(math.atan2(dy,dx)))
                    straight=straight and bool(headings) and all(abs((h-headings[0]+180)%360-180)<=15 for h in headings)
                length=sum(a['length_m'] for a in span); amount,rounding=rounded(length,rounding_settings(document))
                key='straight_template' if straight else 'turning_template'
                text=parameters[key].format(distance=spoken_distance(amount))
                relevant=[r for r in risks if start<=r['offset']<end]
                types={r['type'] for r in relevant}
                for typ,field in (('street','street_warning'),('parking_access','parking_warning'),('other','vehicle_warning'),('unknown','vehicle_warning'),('shared','vehicle_warning')):
                    if typ in types and parameters[field] not in text: text+=' '+parameters[field]
                evidence={'source':'frozen_map_tactile_gap','start_offset':start,'end_offset':end,
                          'oriented_segments':copy.deepcopy(raw['oriented_segments'][start:end]),'length_m':length,
                          'rounding':rounding,'straight':straight,'vehicle_contexts':copy.deepcopy(relevant),
                          'configuration':copy.deepcopy(parameters),'physical_reference_invented':False}
                previous_section=next(s for s in route['sections'] if movements[first-1]['id'] in {a['id'] for a in s['actions']})
                event=notice('tactile_gap_approach',text,previous_section,movements[first-1]['start_offset'],evidence)
                index=next(j for j,e in enumerate(events) if e['section_id']==previous_section['section_id'])
                events.insert(index,event)
                closing=next(e for e in events if e['section_id']==end_section['section_id'] and e['kind'] in ('checkpoint_pending','checkpoint_reference'))
                if closing['kind']=='checkpoint_pending':
                    closing.update(kind='checkpoint_reference',text=parameters['resume_confirmation'],text_sha256=text_hash(parameters['resume_confirmation']))
                    closing['evidence']={'tactile_resume':evidence,'checkpoint':copy.deepcopy(end_section['checkpoint'])}
                elif closing['evidence'].get('tactile_boundary'):
                    closing['evidence']['tactile_resume']=evidence
                story['pending'].append({'code':'tactile_gap_requires_route_review','section_id':end_section['section_id']})
        for index,event in enumerate(events,1):
            event['index']=index;event.pop('id',None)
            event['id']='narrative-'+digest({'route_id':story['route_id'],'event':event})[:24]
    validate_narrative(result,plan,candidate)
    return result
