"""Candidate-local immutable manual adjustments, without map writes or approval."""
from __future__ import annotations
import copy
from .config import ConfigurationError,digest
from .actions import ACTION_FORMS,validate_action_plan
from .scripting import text_hash

METHOD='sigabem.action-review/1'


def departure_context(route):
    movement=next((a for s in route['sections'] for a in s['actions'] if a['kind']=='traverse'),None)
    if not movement or not movement['oriented_segments']:
        raise ConfigurationError('Orientação inicial exige um deslocamento nativo de partida')
    context={'route_id':route['route_id'],'node_id':movement['start_node'],
             'first_oriented_segment':copy.deepcopy(movement['oriented_segments'][0])}
    return {'token':digest(context),**context}


def review_options(plan):
    routes=[]
    for route in plan['routes']:
        sections=[]
        for section in route['sections']:
            references=[];rejected=[]
            for ref in section['checkpoint']['native_candidates']:
                option={'token':digest({'native':ref}),'source':'native','reference':copy.deepcopy(ref),
                        'label':ref.get('reference_description') or ref['entity_id']}
                (rejected if ref['issues'] else references).append(option)
            ref=section['checkpoint']['derived_feature_reference']
            if ref:
                references.append({'token':digest({'derived':ref}),'source':'derived','reference':copy.deepcopy(ref),
                                   'label':ref['reference_until']+' — referência derivada para revisão'})
            if section is route['sections'][-1]:
                last=next(a for a in reversed(section['actions']) if a['kind']=='traverse')
                endpoint={'node_id':section['end_node'],'last_oriented_segment':copy.deepcopy(last['oriented_segments'][-1]),
                          'status':'requires_review','physical_reference_confirmed':False}
                references.append({'token':digest({'route_endpoint':endpoint}),'source':'route_endpoint','reference':endpoint,
                                   'label':'Destino do trajeto — referência física a definir e verificar'})
            sections.append({'section_id':section['section_id'],'reference_choices':references,'ineligible_references':rejected})
        texts=[]
        for slot in route['native_texts']['slots']:
            identity={k:slot[k] for k in ('role','scope','purpose','target_id')}
            eligible=[e for e in route['native_texts']['inventory'] if e['entity_id'] in slot['candidate_text_ids'] and all(e[k]==slot[k] for k in ('role','scope','purpose')) and not e['issues']]
            texts.append({'slot_token':digest(identity),'slot':copy.deepcopy(slot),'choices':[
                {'token':digest({'id':e['entity_id'],'entity_revision':e['entity_revision'],'text_revision':e['text_revision'],'text_hash':e['text_hash']}),
                 'entity_id':e['entity_id'],'record':copy.deepcopy(e['record'])} for e in eligible]})
        routes.append({'route_id':route['route_id'],'sections':sections,'text_slots':texts,'departure':departure_context(route)})
    return routes


def normalize_change(plan,change):
    if not isinstance(change,dict):raise ConfigurationError('Ajuste inválido')
    kind=change.get('kind')
    allowed={'distance_checkpoint':{'kind','route_id','section_id','context_token','source_reference','basis','basis_note','reference_name'},'action_text':{'kind','route_id','section_id','action_id','text','presentation','classification'},
             'checkpoint_instruction':{'kind','route_id','section_id','reference_token','reference_until','reference_name'},
             'initial_orientation':{'kind','route_id','departure_token','text','basis'},
             'checkpoint_choice':{'kind','route_id','section_id','reference_token'},
             'text_choice':{'kind','route_id','slot_token','text_token'}}
    if kind not in allowed or set(change)-allowed[kind]:raise ConfigurationError('Tipo/campo de ajuste não suportado; geometria e aprovações não são editáveis aqui')
    route=next((r for r in plan['routes'] if r['route_id']==change.get('route_id')),None)
    if not route:raise ConfigurationError('Trajeto não pertence ao plano selecionado')
    options=review_options({'routes':[route]})[0]
    if kind=='initial_orientation':
        if change.get('departure_token')!=options['departure']['token']:
            raise ConfigurationError('Orientação inicial aponta para outro nó ou sentido de partida')
        for name,limit in (('text',4000),('basis',2000)):
            if not isinstance(change.get(name),str) or not change[name].strip() or len(change[name])>limit:
                raise ConfigurationError('Informe a instrução inicial e sua base de orientação (até 4000/2000 caracteres)')
        return copy.deepcopy(change)
    if kind=='text_choice':
        slot=next((s for s in options['text_slots'] if s['slot_token']==change.get('slot_token')),None)
        if not slot or not any(c['token']==change.get('text_token') for c in slot['choices']):raise ConfigurationError('Texto não é uma alternativa elegível desse alvo/finalidade na versão congelada')
        return copy.deepcopy(change)
    section=next((s for s in route['sections'] if s['section_id']==change.get('section_id')),None)
    if not section:raise ConfigurationError('Trecho não pertence ao trajeto selecionado')
    if kind=='distance_checkpoint':
        from .distance_checkpoint import normalize
        return normalize(route,section,change)
    if kind in {'checkpoint_choice','checkpoint_instruction'}:
        target=next(s for s in options['sections'] if s['section_id']==section['section_id'])
        if not any(r['token']==change.get('reference_token') for r in target['reference_choices']):raise ConfigurationError('Referência indisponível, desatualizada ou incompatível com o limite do trecho')
        if kind=='checkpoint_instruction':
            for name in ('reference_until','reference_name'):
                value=change.get(name)
                if not isinstance(value,str) or not value.strip() or len(value)>500 or value[-1] in '.!?':
                    raise ConfigurationError('Informe as duas formas da referência, até 500 caracteres e sem pontuação final')
            if not change['reference_until'].startswith('até '):raise ConfigurationError('A aproximação deve começar por até, com a forma gramatical completa')
    else:
        action=next((a for a in section['actions'] if a['id']==change.get('action_id')),None)
        if not action:raise ConfigurationError('Ação não pertence ao trecho selecionado')
        text=change.get('text')
        if not isinstance(text,str) or not text.strip() or len(text)>4000:raise ConfigurationError('Informe o texto do comando, até 4000 caracteres')
        if change.get('presentation') not in {'at_action','section_start'}:raise ConfigurationError('Ponto de apresentação inválido')
        if 'classification' in change and (action['kind']!='turn' or change['classification'] not in {'left','right','straight','turn_back'}):raise ConfigurationError('Classificação de manobra inválida')
    return copy.deepcopy(change)


def edit_key(change):
    kind=change['kind']
    if kind in ('checkpoint_instruction','distance_checkpoint'):
        return edit_key({'kind':'checkpoint_choice','route_id':change['route_id'],'section_id':change['section_id']})
    return digest({k:change[k] for k in ('kind','route_id',*({'initial_orientation':(),'action_text':('section_id','action_id'),'checkpoint_choice':('section_id',),'text_choice':('slot_token',)}[kind]))})


def materialize_review(plan,candidate,review):
    fields={'format','base_plan_key','base_plan_sha256','candidate_sha256','revision','parent_revision','parent_sha256','actor','reason','created_at','operations','edits'}
    if not isinstance(review,dict) or set(review)!=fields or type(review.get('revision')) is not int or review['revision']<1 or type(review.get('parent_revision')) is not int or review['parent_revision']!=review['revision']-1 or not isinstance(review['operations'],list) or not review['operations'] or any(not isinstance(review.get(k),str) or not review[k].strip() for k in ('actor','reason','created_at')):raise ConfigurationError('Metadados da revisão manual inválidos')
    if review.get('format')!=METHOD or review.get('base_plan_sha256')!=digest(plan) or review.get('candidate_sha256')!=digest(candidate):raise ConfigurationError('Revisão aponta para outro plano/candidato')
    edits=review.get('edits')
    if not isinstance(edits,list) or len(edits)>2000:raise ConfigurationError('Conjunto de ajustes inválido')
    effective=copy.deepcopy(plan);seen=set();option_routes={r['route_id']:r for r in review_options(plan)}
    for entry in edits:
        base_fields={'key','change','actor','reason','created_at','introduced_revision'}
        if not isinstance(entry,dict) or not base_fields<=set(entry) or set(entry)-base_fields-{'reapplication'} or type(entry.get('introduced_revision')) is not int or not 1<=entry['introduced_revision']<=review['revision']:raise ConfigurationError('Proveniência de ajuste inválida')
        if 'reapplication' in entry:
            provenance=entry['reapplication']
            fields={'report_key','report_sha256','source_review_key','source_review_sha256','source_edit_key','source_actor','source_reason'}
            if not isinstance(provenance,dict) or set(provenance)!=fields or any(not isinstance(v,str) or not v.strip() for v in provenance.values()):raise ConfigurationError('Proveniência de reaplicação inválida')
        change=normalize_change(plan,entry['change']);key=edit_key(change)
        if entry.get('key')!=key or key in seen or not isinstance(entry.get('actor'),str) or not entry['actor'].strip() or not isinstance(entry.get('reason'),str) or not entry['reason'].strip():raise ConfigurationError('Identidade/autoria/motivo de ajuste inválidos')
        seen.add(key)
    for route in effective['routes']:
        changes=[e for e in edits if e['change']['route_id']==route['route_id']]
        route['manual_pending']=[]
        orientation=next((e for e in changes if e['change']['kind']=='initial_orientation'),None)
        if orientation:
            route['initial_orientation']={'text':orientation['change']['text'],'basis':orientation['change']['basis'],
                'departure':departure_context(route),'adjustment':copy.deepcopy(orientation),
                'status':'draft_requires_review','physical_approval_granted':False}
            route['pending']=[p for p in route['pending'] if p['code']!='initial_user_orientation_requires_review']
            route['manual_pending'].append({'code':'initial_orientation_requires_editorial_and_field_review'})
        for section in route['sections']:
            action_edits={e['change']['action_id']:e for e in changes if e['change']['kind']=='action_text' and e['change']['section_id']==section['section_id']}
            removed=[c for c in section['action_clips'] if set(c['action_ids'])&set(action_edits)]
            section['superseded_clips']=copy.deepcopy(removed)
            section['action_clips']=[c for c in section['action_clips'] if not set(c['action_ids'])&set(action_edits)]
            for action in section['actions']:
                entry=action_edits.get(action['id'])
                if not entry:continue
                change=entry['change']
                if action['kind']=='traverse' and action['mode']=='metric_guidance' and candidate['package']['configuration']['effective']['configuration'].get('preparation',{}).get('allow_metric_guidance') is not True:
                    raise ConfigurationError('Orientação por medidas está desabilitada nessa configuração; gere outro candidato para mudar essa escolha')
                action['manual_override']=copy.deepcopy(entry)
                if 'classification' in change:
                    action['classification']=change['classification'];action['canonical_action']=ACTION_FORMS.get(change['classification'])
                offset=section['actions'][0].get('offset',section['actions'][0].get('start_offset')) if change['presentation']=='section_start' else action.get('offset',action.get('start_offset'))
                section['action_clips'].append({'kind':'manual_action_text','expression':'manual','action_ids':[action['id']],
                    'text':change['text'],'text_sha256':text_hash(change['text']),'offset':offset,
                    'sequence_index':section['actions'].index(action),'review_status':'draft','physical_presentation':'requires_review',
                    'source':'candidate_local_adjustment','adjustment_key':entry['key'],'actor':entry['actor'],'reason':entry['reason']})
            section['action_clips'].sort(key=lambda c:(c['offset'],c['sequence_index']))
            now_covered={a for c in section['action_clips'] for a in c['action_ids']}
            missing={a for c in removed for a in c['action_ids']}-now_covered
            if missing:route['manual_pending'].append({'code':'manual_group_recomposition_required','section_id':section['section_id'],'action_ids':sorted(missing)})
            selected=next((e for e in changes if e['change']['kind'] in {'checkpoint_choice','checkpoint_instruction'} and e['change']['section_id']==section['section_id']),None)
            if selected:
                target=next(s for s in option_routes[route['route_id']]['sections'] if s['section_id']==section['section_id'])
                choice=next(c for c in target['reference_choices'] if c['token']==selected['change']['reference_token'])
                section['checkpoint']['selected_reference']={'choice':copy.deepcopy(choice),'adjustment':copy.deepcopy(selected),'status':'selected_for_review'}
                if selected['change']['kind']=='checkpoint_instruction':
                    section['checkpoint']['instruction']={'reference_until':selected['change']['reference_until'],
                        'reference_name':selected['change']['reference_name'],'reference_token':choice['token'],
                        'status':'draft_requires_review','physical_approval_granted':False}
        for section in route['sections']:
            distance=next((e for e in changes if e['change']['kind']=='distance_checkpoint' and e['change']['section_id']==section['section_id']),None)
            if distance:
                from .distance_checkpoint import materialize
                section['checkpoint']['distance_instruction']=materialize(route,section,distance,candidate)
                route['manual_pending'].append({'code':'distance_checkpoint_requires_editorial_and_field_review','section_id':section['section_id']})
        for entry in (e for e in changes if e['change']['kind']=='text_choice'):
            change=entry['change'];target=next(s for s in option_routes[route['route_id']]['text_slots'] if s['slot_token']==change['slot_token'])
            choice=next(c for c in target['choices'] if c['token']==change['text_token'])
            original=target['slot'];slot=next(s for s in route['native_texts']['slots'] if all(s[k]==original[k] for k in ('role','scope','purpose','target_id')))
            slot.update(selected_text_id=choice['entity_id'],status='selected_by_manual_review',selection_provenance=copy.deepcopy(entry))
            for text in route['native_texts']['inventory']:
                if all(text[k]==slot[k] for k in ('role','scope','purpose')):text['selected']=text['entity_id']==choice['entity_id']
        route['manual_pending'].append({'code':'manual_adjustments_require_editorial_and_field_review'})
    effective['manual_review']={'format':METHOD,'revision':review['revision'],'base_plan_sha256':review['base_plan_sha256'],
                                'actor':review['actor'],'reason':review['reason'],'edits':copy.deepcopy(edits),
                                'scope':'this_candidate_only','physical_approval_granted':False}
    validate_action_plan(effective,candidate)
    return effective
