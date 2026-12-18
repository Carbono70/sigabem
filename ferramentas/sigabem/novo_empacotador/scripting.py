"""Native territorial text selection and deterministic editorial drafts.

No geometric turn inference, legacy imports, synthesis or physical approval.
"""
from __future__ import annotations
import copy
from datetime import datetime
import hashlib
import math
import re
import string
from .config import ConfigurationError, digest, _number
from .sectioning import prepare_section_draft

METHOD = 'sigabem.editorial-draft/1'
TEMPLATES = {
    'checkpoint_reference':{'reference'},
    'metric_distance':{'distance'},
    'tactile_distance':{'distance'},'tactile_follow':set(),'turn_after_distance':{'action'},'turn_at_section_start':{'action'},
    'continue_until':{'reference_until'},'at_reference':{'reference_object','action'},
    'approach_then_action':{'reference_until','action'},'at_start':{'reference_of','action'},
    'at_end':{'reference_of','action'},'after_reference':{'reference_object','action'},
    'close_after_reference':{'reference_object','action'},'close_at_end':{'reference_of','action'},
    'close_pair':{'first_action','second_action'},'ordered_pair':{'first_action','second_action'},
    'approach_then_close_pair':{'reference_until','first_action','second_action'},'close_followup':{'action'}}
CONDITIONS = {'vehicle','non_tactile','stairs','single_step_unmarked','single_step_marked',
              'single_step_unknown_warning','obstacle_unmarked','obstacle_marked',
              'obstacle_unknown_warning','tactile_defect','tactile_resume',
              'ramp_entry_unmarked','ramp_exit_unmarked'}
POLICIES = {'report_only','require_review','require_resolution'}


def text_hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _variants(values, variables=frozenset()):
    if not isinstance(values,list) or not values or any(not isinstance(x,str) or not x.strip() or len(x)>500 for x in values) or len(set(values))!=len(values):
        raise ConfigurationError('Catálogo: lista não vazia de variantes distintas, até 500 caracteres')
    for value in values:
        fields=set()
        try:
            for _,name,spec,conversion in string.Formatter().parse(value):
                if name is not None:
                    if spec or conversion or name not in variables:
                        raise ConfigurationError('Variável/formatação não permitida no catálogo')
                    fields.add(name)
        except ValueError as exc:
            raise ConfigurationError('Expressão editorial inválida') from exc
        if fields != set(variables):
            raise ConfigurationError('Todas as variantes devem manter as variáveis documentadas')


def validate_settings(document, required=False):
    if required and not {'navigation_texts','editorial'} <= set(document):
        raise ConfigurationError('Preparação editorial exige navigation_texts e editorial na configuração congelada')
    if 'navigation_texts' in document:
        n=document['navigation_texts']
        if not isinstance(n,dict) or set(n)!={'allow_general','variant_policy','missing_text_policy'} or type(n['allow_general']) is not bool or n['variant_policy'] not in {'prefer_profile_specific','explicit_resolution'} or n['missing_text_policy'] not in POLICIES:
            raise ConfigurationError('navigation_texts: parâmetros ou valores inválidos')
    if 'editorial' not in document:return
    e=document['editorial']
    if not isinstance(e,dict) or set(e)!={'close_decisions_m','merge_forward','farewell','confirmation_reminder','variation','templates','rules'}:
        raise ConfigurationError('editorial: campos documentados obrigatórios; desconhecidos não são ignorados')
    _number(e['close_decisions_m'],'close_decisions_m')
    if e['close_decisions_m']>10 or type(e['merge_forward']) is not bool:raise ConfigurationError('Parâmetros editoriais inválidos')
    _variants(e['farewell'])
    reminder=e['confirmation_reminder']
    if not isinstance(reminder,dict) or set(reminder)!={'frequency','variants'} or reminder['frequency'] not in {'first_checkpoint','every_checkpoint','off'}:raise ConfigurationError('Lembrete de confirmação inválido')
    _variants(reminder['variants'])
    v=e['variation']
    if not isinstance(v,dict) or set(v)!={'mode','seed','avoid_consecutive_repetition'} or v['mode'] not in {'fixed','seeded'} or type(v['seed']) is not int or v['seed']<0 or type(v['avoid_consecutive_repetition']) is not bool:raise ConfigurationError('Variação editorial inválida')
    if not isinstance(e['templates'],dict) or set(e['templates'])-set(TEMPLATES):raise ConfigurationError('Expressão editorial desconhecida')
    for name,values in e['templates'].items():_variants(values,TEMPLATES[name])
    if not isinstance(e['rules'],list):raise ConfigurationError('Regras editoriais devem ser uma lista')
    ids=set()
    for rule in e['rules']:
        if not isinstance(rule,dict) or set(rule)!={'id','enabled','condition','targets','placement','priority','variants'}:raise ConfigurationError('Campos de regra editorial inválidos')
        if not isinstance(rule['id'],str) or not rule['id'].strip() or rule['id'] in ids:raise ConfigurationError('IDs editoriais devem ser únicos')
        ids.add(rule['id'])
        if type(rule['enabled']) is not bool or rule['condition'] not in CONDITIONS or rule['placement'] not in {'before_actions','after_actions'}:raise ConfigurationError('Condição/posição editorial inválida')
        targets=rule['targets']
        if not isinstance(targets,list) or not targets or any(t not in {'overview','sections','instructions'} for t in targets) or len(set(targets))!=len(targets):raise ConfigurationError('Alvos editoriais inválidos')
        _number(rule['priority'],'priority',0,True)
        if rule['priority']>100:raise ConfigurationError('priority deve ficar entre 0 e 100')
        _variants(rule['variants'])


class Composer:
    def __init__(self, editorial, route_id):
        self.editorial,self.route_id=editorial,route_id
        self.counts,self.last={},{}

    def choose(self,key,variants):
        v=self.editorial['variation'];ordinal=self.counts.get(key,0)
        index=0 if v['mode']=='fixed' else int(digest({'seed':v['seed'],'route':self.route_id,'expression':key,'ordinal':ordinal}),16)%len(variants)
        if v['mode']=='seeded' and v['avoid_consecutive_repetition'] and len(variants)>1 and index==self.last.get(key):index=(index+1)%len(variants)
        self.counts[key]=ordinal+1;self.last[key]=index
        return {'expression':key,'variant_index':index,'ordinal':ordinal,'text':variants[index],
                'catalogue_sha256':digest(variants)}

    def expression(self,name,variables,*,context=None):
        if name not in TEMPLATES or name not in self.editorial['templates']:raise ConfigurationError('Expressão necessária ausente: '+name)
        context=context or {}
        relation={'checkpoint_reference':'checkpoint','metric_distance':'movement','tactile_distance':'movement','tactile_follow':'movement','turn_after_distance':'after_distance','turn_at_section_start':'checkpoint_start','continue_until':'approach','at_reference':'at','approach_then_action':'approach_then_action',
                  'at_start':'start','at_end':'end','after_reference':'after','close_after_reference':'after',
                  'close_at_end':'end','close_pair':'ordered_actions','ordered_pair':'ordered_actions',
                  'approach_then_close_pair':'approach_then_ordered_actions','close_followup':'followup'}[name]
        if context.get('relation')!=relation or context.get('crosses_mandatory_checkpoint') is not False:
            raise ConfigurationError('Relação espacial e ausência de confirmação intermediária devem ser explícitas')
        if name.startswith('close_') or name=='approach_then_close_pair':
            distance=context.get('separation_m');threshold=self.editorial['close_decisions_m']
            close=context.get('immediate_documented') is True or (type(distance) in (int,float) and distance>=0 and threshold>0 and distance<threshold)
            if not close:raise ConfigurationError('Proximidade não documentada; não usar logo')
        if name=='close_followup' and context.get('group_started') is not True:raise ConfigurationError('Continuação próxima exige grupo já iniciado')
        if set(variables)!=TEMPLATES[name] or any(not isinstance(v,str) or not v.strip() or v[-1] in '.!?' for v in variables.values()):raise ConfigurationError('Variáveis editoriais incompletas ou com pontuação final')
        # Caller must supply grammatical forms from a reviewed event plan. This
        # function never manufactures an action, article or spatial relationship.
        if 'reference_until' in variables and not variables['reference_until'].startswith('até '):raise ConfigurationError('reference_until deve incluir até e a referência')
        choice=self.choose('template:'+name,self.editorial['templates'][name])
        resolved=choice['text'].format(**variables)
        choice['text']=resolved[0].upper()+resolved[1:]
        choice['variables']=copy.deepcopy(variables)
        return choice


def _entities(snapshot):
    return {r['id']:r for r in snapshot.get('editor_records',[]) if not r.get('deleted')}


def _text_issues(entity, entities, revision):
    data=entity.get('data',{});r=data.get('record');issues=[]
    if data.get('contract_version')!='navigation-texts-v1' or not isinstance(r,dict):return ['unsupported_text_contract']
    if r.get('id')!=entity['id'] or type(r.get('revision')) is not int or r['revision']<1:return ['invalid_text_identity']
    if not isinstance(r.get('text'),str) or not r['text'].strip() or len(r['text'])>12000 or r.get('text_hash')!=text_hash(r['text']):issues.append('invalid_text_hash_or_body')
    if r.get('language')!='pt-BR' or r.get('support_profile') not in {'general','visual','mobility','circulation'}:issues.append('invalid_text_classification')
    if r.get('review_status') not in {'draft','in_review','approved'} or r.get('fact_check_status') not in {'unverified','confirmed','not_applicable','conflicting'}:issues.append('invalid_text_review_state')
    if r.get('fact_check_status')=='conflicting':issues.append('conflicting_text_facts')
    if not isinstance(r.get('orientation_basis'),str) or not r['orientation_basis'].strip() or r['orientation_basis']=='not_specified':issues.append('orientation_basis_missing')
    target=entities.get(r.get('target_id'))
    if not target:issues.append('text_target_missing')
    else:
        d=target['data'];kind=('unit' if d.get('locality_type')=='unit_establishment' else 'locality') if d.get('type')=='locality_record' else 'access' if target.get('kind')=='feature' and d.get('geometry',{}).get('type')=='Point' else None
        if kind!=r.get('target_type'):issues.append('text_target_type_mismatch')
        if type(r.get('target_revision')) is not int or r['target_revision']!=target.get('rev'):issues.append('text_target_revision_stale_or_missing')
    for key in ('source_refs','conditions','evidence_refs','review_notes'):
        if not isinstance(r.get(key),list):issues.append('invalid_'+key)
    for ref in r.get('source_refs',[]) if isinstance(r.get('source_refs'),list) else []:
        if not isinstance(ref,dict):issues.append('invalid_source_ref');continue
        if ref.get('map_revision') is not None and (type(ref['map_revision']) is not int or ref['map_revision']!=revision):issues.append('text_map_revision_stale')
        if ref.get('target_revision') is not None:
            source=entities.get(ref.get('target_id'))
            if not source or type(ref['target_revision']) is not int or ref['target_revision']!=source.get('rev'):issues.append('text_source_revision_stale')
    for c in r.get('conditions',[]) if isinstance(r.get('conditions'),list) else []:
        if not isinstance(c,dict) or not isinstance(c.get('entity_id'),str) or not isinstance(c.get('field'),str) or type(c.get('entity_revision')) is not int or 'expected' not in c:issues.append('invalid_text_condition');continue
        source=entities.get(c['entity_id']);value=source.get('data') if source else None
        if not source or source.get('rev')!=c['entity_revision']:issues.append('text_condition_source_stale');continue
        for key in c['field'].split('.'):
            value=value.get(key) if isinstance(value,dict) else None
        if value is None or type(value) is not type(c['expected']) or value!=c['expected']:issues.append('text_condition_not_satisfied')
    if r.get('review_status')=='approved' and (r.get('fact_check_status') not in {'confirmed','not_applicable'} or not r.get('reviewed_by') or not r.get('reviewed_at')):issues.append('invalid_editorial_approval')
    if r.get('review_status')=='approved' and isinstance(r.get('text'),str) and re.search(r'\bXX\b|\bBloco X\b|\bN metros\b|\bmais de N\b',r['text']):issues.append('unresolved_text_placeholder')
    return sorted(set(issues))


def _approved_confirmed(entry):
    record=entry['record']
    if record.get('review_status')!='approved' or record.get('fact_check_status') not in ('confirmed','not_applicable'):
        return False
    if not isinstance(record.get('reviewed_by'),str) or not record['reviewed_by'].strip():return False
    try:
        return datetime.fromisoformat(record['reviewed_at']).tzinfo is not None
    except (KeyError,TypeError,ValueError):
        return False


def select_native_texts(snapshot, request, settings, *, selection_version=1):
    if type(selection_version) is not int or selection_version not in (1,2):raise ConfigurationError("Versão de seleção territorial inválida")
    entities=_entities(snapshot);inventory=[];slots=[]
    for role,purposes in (('origin',('exit_guidance',)),('destination',('arrival_guidance','entry_guidance'))):
        access=request[role+'_id'];locality=request.get(role+'_locality_id')
        for scope,target in (('locality',locality),('access',access)):
            if not target:continue
            for purpose in purposes:
                relevant=[]
                for entity in entities.values():
                    data=entity.get('data',{});r=data.get('record',{})
                    if entity.get('kind')!='source' or data.get('type')!='navigation_text' or not isinstance(r,dict) or r.get('target_id')!=target or r.get('purpose')!=purpose:continue
                    try:issues=_text_issues(entity,entities,snapshot['revision'])
                    except (TypeError,KeyError,ValueError):issues=['malformed_native_text']
                    if r.get('support_profile')!='visual' and not (settings['allow_general'] and r.get('support_profile')=='general'):issues.append('profile_ineligible')
                    if r.get('applicable_access_id') and r['applicable_access_id']!=access:issues.append('access_ineligible')
                    entry={'entity_id':entity['id'],'entity_revision':entity.get('rev'),'text_revision':r.get('revision'),
                           'text_hash':r.get('text_hash'),'role':role,'scope':scope,'purpose':purpose,
                           'issues':sorted(set(issues)),'selected':False,'record':copy.deepcopy(r)}
                    inventory.append(entry)
                    if not issues:relevant.append(entry)
                eligible=relevant
                if settings['variant_policy']=='prefer_profile_specific' and any(e['record']['support_profile']=='visual' for e in relevant):eligible=[e for e in relevant if e['record']['support_profile']=='visual']
                preferred=eligible
                approved=[e for e in eligible if _approved_confirmed(e)]
                if selection_version==2 and settings['variant_policy']=='prefer_profile_specific' and approved:
                    preferred=approved
                selected=preferred[0] if len(preferred)==1 else None
                if selected:selected['selected']=True
                slots.append({'role':role,'scope':scope,'target_id':target,'purpose':purpose,
                              'status':'selected' if selected else 'requires_explicit_resolution' if eligible else 'not_supplied' if purpose=='entry_guidance' else 'missing',
                              'missing_policy':settings['missing_text_policy'],
                              'candidate_text_ids':[e['entity_id'] for e in eligible],
                              'selected_text_id':selected['entity_id'] if selected else None})
                if selection_version==2:slots[-1]['selection_basis']='sole_approved_confirmed' if selected and preferred is approved else 'sole_eligible' if selected else 'ambiguous_or_missing'
    return {'slots':slots,'inventory':inventory}


def build_reference_context(snapshot):
    # Invocation-local index only; no approval or hash validation is cached.
    entities=_entities(snapshot)
    return {'snapshot':snapshot,'records':snapshot.get('editor_records'),
            'record_count':len(snapshot.get('editor_records',[])),
            'revision':snapshot.get('revision'),'entities':entities,
            'references':tuple(e for e in entities.values()
                if e.get('kind')=='source' and e.get('data',{}).get('type')=='orientation_transition')}


def native_reference_candidates(snapshot, route, section, *, context=None):
    steps=route['oriented_segments'];b=section['end_offset'];out=[]
    if b==len(steps):return out
    if context is None:context=build_reference_context(snapshot)
    if (context.get('snapshot') is not snapshot or context.get('records') is not snapshot.get('editor_records')
        or context.get('record_count')!=len(snapshot.get('editor_records',[]))
        or context.get('revision')!=snapshot.get('revision')):
        raise ConfigurationError('Contexto de referências pertence a outra fonte/operação')
    entities=context['entities']
    for entity in context['references']:
        d=entity.get('data',{});anchors=d.get('anchors',{})
        if entity.get('kind')!='source' or d.get('type')!='orientation_transition':continue
        if not isinstance(anchors,dict) or any(not isinstance(anchors.get(key),dict) for key in ('from','to')):continue
        if not all(anchors.get(key,{}).get('segment_id')==step['segment_id'] and anchors[key].get('direction')==step['direction'] for key,step in (('from',steps[b-1]),('to',steps[b]))):continue
        issues=[]
        if d.get('contract_version')!='sigabem.orientation-transition/1' or d.get('schema_version')!=1:issues.append('unsupported_reference_contract')
        for key,step,arrival in (('from',steps[b-1],True),('to',steps[b],False)):
            anchor=anchors[key];e=entities.get(step['segment_id']);fraction=(1 if step['direction']=='forward' else 0) if arrival else (0 if step['direction']=='forward' else 1)
            if anchor.get('fraction')!=fraction:issues.append('reference_not_at_section_boundary')
            if not e or anchor.get('segment_revision')!=e.get('rev'):issues.append('reference_segment_revision_stale')
            if not e or anchor.get('geometry_sha256')!=digest(e['data'].get('geometry')) or anchor.get('segment_sha256')!=digest({k:e[k] for k in ('id','rev','data')}):issues.append('reference_segment_hash_stale')
            geometry=e['data'].get('geometry',{}) if e else {}
            if geometry.get('type')!='LineString' or not isinstance(geometry.get('coordinates'),list) or len(geometry['coordinates'])<2:issues.append('reference_geometry_missing')
            node=e['data'].get('nodeA' if fraction==0 else 'nodeB') if e else None
            if node!=section['end_node']:issues.append('reference_native_node_mismatch')
            mode=d.get('from_mode' if key=='from' else 'to_mode')
            if mode not in {'tactile_follow','metric_guidance'} or not e or e['data'].get('piso_tatil') is not (mode=='tactile_follow'):issues.append('reference_mode_not_verified')
        if d.get('reference_kind') not in {'operational','physical_landmark','tactile_physical'}:issues.append('reference_kind_unknown')
        if not isinstance(d.get('reference_description'),str) or not d['reference_description'].strip():issues.append('reference_description_missing')
        if d.get('review_status')!='approved' or d.get('approval_scope')!='physical_guidance' or d.get('physical_passage_confirmed') is not True or d.get('connection_review_status')!='confirmed' or not d.get('evidence') or not d.get('reviewed_by') or not d.get('reviewed_at'):issues.append('physical_reference_review_pending')
        distance=d.get('distance',{})
        if not isinstance(distance,dict) or any(type(distance.get(k)) not in (int,float) or not math.isfinite(distance[k]) or distance[k]<(0 if k=='uncertainty_m' else .0000001) for k in ('value_m','uncertainty_m')) or distance.get('source') not in {'map','field'} or distance.get('review_status')!='reviewed' or not d.get('surface') or d.get('pending_notes')!=[]:issues.append('reference_physical_metadata_pending')
        out.append({'entity_id':entity['id'],'entity_revision':entity.get('rev'),'reference_description':d.get('reference_description'),
                    'approval_scope':d.get('approval_scope'),'source_sha256':digest(d),'issues':sorted(set(issues)),
                    'checkpoint_approved':False})
    return out


def _warning_events(edges,steps):
    events=[];previous=None
    def add(i,condition,event_id):events.append({'offset':i,'condition':condition,'event_id':event_id,'segment_id':edges[i].id})
    for i,e in enumerate(edges):
        a=e.attributes;prev=previous.attributes if previous else {}
        if a.get('piso_tatil') is False and prev.get('piso_tatil') is not False:add(i,'non_tactile','gap:'+e.id)
        if a.get('piso_tatil') is True and prev.get('piso_tatil') is False:add(i,'tactile_resume','resume:'+e.id)
        crossing=a.get('vehicle_crossing') is True and not (prev.get('vehicle_crossing') is True and a.get('vehicle_crossing_id') and a.get('vehicle_crossing_id')==prev.get('vehicle_crossing_id'))
        shared=a.get('vehicle_shared_circulation') is True and (prev.get('vehicle_shared_circulation') is not True or a.get('vehicle_shared_zone_id')!=prev.get('vehicle_shared_zone_id'))
        if crossing or shared:add(i,'vehicle','vehicle:'+str(a.get('vehicle_crossing_id') or e.id))
        if a.get('escada') is True:
            count=a.get('step_count')
            if count==1:
                observations=[a.get('warning_tactile_paving_a'),a.get('warning_tactile_paving_b')]
                status='unmarked' if any(v is False for v in observations) else 'marked' if all(v is True for v in observations) else 'unknown_warning'
                add(i,'single_step_'+status,'step:'+e.id)
            elif type(count) is int and count>1:add(i,'stairs','stairs:'+e.id)
        if a.get('rampa') is True:
            entry,exit=('a','b') if steps[i]['direction']=='forward' else ('b','a')
            if a.get('warning_tactile_paving_'+entry) is False:add(i,'ramp_entry_unmarked','ramp-entry:'+e.id)
            if a.get('warning_tactile_paving_'+exit) is False:add(i,'ramp_exit_unmarked','ramp-exit:'+e.id)
        for j,obstacle in enumerate(a.get('obstacles',[])):
            obs=[obstacle.get('warning_tactile_paving_a'),obstacle.get('warning_tactile_paving_b')]
            status='unmarked' if any(v is False for v in obs) else 'marked' if all(v is True for v in obs) else 'unknown_warning'
            add(i,'obstacle_'+status,'obstacle:'+str(obstacle.get('id') or e.id+':'+str(j)))
        if a.get('tactile_defect') is True and a.get('piso_tatil') is True:add(i,'tactile_defect','defect:'+e.id)
        previous=e
    return events


def prepare_editorial_draft(candidate, snapshot, manual_cuts=None, *, native_selection_version=1):
    if type(native_selection_version) is not int or native_selection_version not in (1,2):raise ConfigurationError("Versão de seleção territorial inválida")
    from .config import configure
    from .model import graph_from_snapshot
    section_draft=prepare_section_draft(candidate,snapshot,manual_cuts)
    effective=candidate['package']['configuration']['effective'];document=effective['configuration']
    validate_settings(document,required=True)
    config=configure(document,effective['resolved_adjustments']);graph=graph_from_snapshot(snapshot,config)
    output=[]
    reference_context=build_reference_context(snapshot)
    by_route={r['id']:(pair,r) for pair in candidate['package']['pairs'] for r in pair['routes']}
    for divided in section_draft['routes']:
        pair,route=by_route[divided['route_id']];composer=Composer(document['editorial'],route['id'])
        territorial=select_native_texts(snapshot,pair['request'],document['navigation_texts'],selection_version=native_selection_version)
        pending=copy.deepcopy(divided['pending'])
        for slot in territorial['slots']:
            if slot['status'] in {'missing','requires_explicit_resolution'}:pending.append({'code':'navigation_text_'+slot['status'],'slot':{k:v for k,v in slot.items() if k!='candidate_text_ids'}})
        for entry in territorial['inventory']:
            if entry['selected']:pending.append({'code':'native_text_requires_route_review','text_id':entry['entity_id'],'review_status':entry['record']['review_status'],'fact_check_status':entry['record']['fact_check_status']})
        edges=[graph.edges[x['segment_id']] for x in route['oriented_segments']]
        events=_warning_events(edges,route['oriented_segments']);sections=[]
        for section in divided['sections']:
            clips=[];references=native_reference_candidates(snapshot,route,section,context=reference_context)
            for event in events:
                if not section['start_offset']<=event['offset']<section['end_offset']:continue
                if event['condition']=='tactile_resume' and not (event['offset']==section['start_offset'] and section['start_offset']>0 and any(not ref['issues'] for ref in native_reference_candidates(snapshot,route,dict(section,end_offset=section['start_offset'],end_node=section['start_node']),context=reference_context))):
                    pending.append({'code':'tactile_resume_reference_pending','segment_id':event['segment_id']});continue
                rules=sorted((r for r in document['editorial']['rules'] if r['enabled'] and r['condition']==event['condition'] and 'sections' in r['targets']),key=lambda r:(-r['priority'],r['id']))
                if not rules and not any(r['condition']==event['condition'] for r in document['editorial']['rules']):pending.append({'code':'editorial_warning_not_configured','condition':event['condition'],'segment_id':event['segment_id']})
                for rule in rules:
                    clip=composer.choose('rule:'+rule['id'],rule['variants'])
                    clip.update({'kind':'warning','event':copy.deepcopy(event),'priority':rule['priority'],
                                 'placement':rule['placement'],'physical_presentation':'requires_review',
                                 'source':'map_attributes','review_status':'draft'})
                    clips.append(clip)
                    pending.append({'code':'warning_presentation_and_duplication_review','event_id':event['event_id'],'rule_id':rule['id']})
            clips.sort(key=lambda c:(c['event']['offset'],c['placement']!='before_actions',-c['priority'],c['expression']))
            pending.append({'code':'oriented_action_plan_missing','section_id':section['id']})
            sections.append({'section_id':section['id'],'index':section['index'],'segment_ids':section['segment_ids'],
                             'reference_candidates':references,'checkpoint_status':'requires_review','clips':clips,
                             'action_plan_status':'missing','script_status':'incomplete','audio_status':'pending'})
        output.append({'route_id':route['id'],'pair_id':pair['id'],'native_texts':territorial,'sections':sections,
                       'condition_events':events,'output_target':'sections',
                       'pending':pending,'status':'incomplete_requires_review'})
    return {'format':METHOD,'method_version':'editorial/1','stage':'draft',
            **({'native_selection_version':2} if native_selection_version==2 else {}),
            'candidate_sha256':digest(candidate),'section_draft_sha256':digest(section_draft),
            'map':copy.deepcopy(candidate['package']['map']),'configuration_sha256':config.sha256,
            'catalogue_sha256':digest(document['editorial']),'routes':output,
            'approval':{'editorial':'not_evaluated','listening':'not_evaluated','field':'not_evaluated'},
            'audio_synthesized':False,'publication_performed':False,
            'limitations':['Native prose preserved verbatim; selected source text is not route approval',
                           'No turns, distances, movements, checkpoint confirmations or farewell invented',
                           'Warnings require presentation and duplication review against territorial text',
                           'Only section warning output composed; overview and individual instruction outputs pending',
                           'close_decisions and merge_forward require an oriented action plan; no commands merged']}
