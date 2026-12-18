"""Propose draft checkpoint grammar from explicit native feature classifications."""
import copy
from .config import digest,ConfigurationError
from .reviewing import review_options,normalize_change


def suggest(plan):
    options={r['route_id']:r for r in review_options(plan)};proposals=[];skipped=[]
    for route in plan['routes']:
        choices={s['section_id']:s for s in options[route['route_id']]['sections']}
        for section in route['sections']:
            cp=section['checkpoint'];target={'route_id':route['route_id'],'section_id':section['section_id']}
            if cp.get('instruction') or cp.get('selected_reference'):
                skipped.append({**target,'reason':'existing_checkpoint_adjustment_preserved'});continue
            available=choices[section['section_id']]['reference_choices']
            derived=[c for c in available if c['source']=='derived']
            # A single native candidate is a separate editorial decision; do not
            # silently prefer our derived noun over that explicit source.
            if len(derived)!=1 or any(c['source'] in ('native','route_endpoint') for c in available):
                skipped.append({**target,'reason':'no_unique_derived_feature_or_explicit_choice_required'});continue
            choice=derived[0];ref=choice['reference'];relation=ref.get('relation');noun=ref.get('reference_of')
            if (ref.get('source')!='native_segment_classification' or relation not in ('start','end')
                or noun not in ('da rampa','da escadaria') or ref.get('status')!='requires_review'
                or ref.get('physical_reference_confirmed') is not False):
                skipped.append({**target,'reason':'unsupported_derived_reference'});continue
            expected='até o '+('início' if relation=='start' else 'final')+' '+noun
            if ref.get('reference_until')!=expected:
                skipped.append({**target,'reason':'derived_grammar_mismatch'});continue
            change={'kind':'checkpoint_instruction',**target,'reference_token':choice['token'],
                    'reference_until':expected,'reference_name':expected.removeprefix('até ')}
            normalize_change(plan,change)
            value={'change':change,'section_index':section['index'],'node_id':section['end_node'],
                   'source':copy.deepcopy(ref),'status':'draft_requires_review','physical_approval_granted':False}
            value['key']=digest(value);proposals.append(value)
    return {'format':'sigabem.checkpoint-feature-suggestions/1','action_plan_sha256':digest(plan),
            'proposals':proposals,'skipped':skipped,'sources_modified':False,'approval_granted':False,
            'meaning':'Propostas baseadas no início/final cadastrado da rampa/escadaria; não comprovam percepção física nem chegada do usuário.'}
