"""Read-only triage of frozen narratives. Suggestions never become route commands."""
from __future__ import annotations
import copy
from collections import Counter
from .config import digest
from .narrative import validate_narrative
from .actions import validate_action_plan
from .reviewing import review_options


def audit(candidate, plan, narrative):
    """Group by oriented context, retaining every occurrence and source hash."""
    validate_action_plan(plan, candidate)
    validate_narrative(narrative, plan, candidate)
    options={r['route_id']:r for r in review_options(plan)}
    stories={r['route_id']:r for r in narrative['routes']}
    checkpoints={}; departures={}; handoffs=[]
    for route in plan['routes']:
        story=stories[route['route_id']]
        choices={s['section_id']:s for s in options[route['route_id']]['sections']}
        all_actions=[a for s in route['sections'] for a in s['actions']]
        movements=[a for a in all_actions if a['kind']=='traverse']
        first=movements[0]
        selected=[t for t in route['native_texts']['inventory'] if t['selected'] and t['purpose']=='exit_guidance']
        texts=[{k:t[k] for k in ('entity_id','entity_revision','text_hash','scope')} for t in selected]
        if any(e['kind']=='initial_orientation_pending' for e in story['events']):
            context={'node_id':first['start_node'],'first_oriented_segment':first['oriented_segments'][0],
                     'departure_texts':texts,
                     'departure_slots':[{k:slot[k] for k in ('scope','target_id','status')}
                         for slot in route['native_texts']['slots'] if slot['purpose']=='exit_guidance']}
            key=digest(context)
            group=departures.setdefault(key,{'context_key':key,'context':copy.deepcopy(context),'occurrences':[],
                'classification':'heading_requires_explicit_binding','operational':False})
            group['occurrences'].append({'route_id':route['route_id'],'pair_id':route['pair_id']})
        # A source evidence node is only a proposal for a handoff, never executable approval.
        for text in selected:
            for evidence in text['record'].get('evidence_refs',[]):
                node=evidence.get('convergence_node_id') if isinstance(evidence,dict) else None
                if not node:continue
                matches=[i for i,m in enumerate(movements) if m['end_node']==node]
                issue='convergence_not_on_route' if not matches else 'convergence_repeated_on_route' if len(matches)!=1 else 'departure_prose_overlaps_route_prefix'
                item={'route_id':route['route_id'],'text_id':text['entity_id'],'text_hash':text['text_hash'],
                      'text_revision':text['text_revision'],'convergence_node_id':node,'classification':issue,
                      'source_evidence':copy.deepcopy(evidence),'executable':False,'operational':False,
                      'requires':['explicit_source_pinned_handoff','covered_action_binding','outgoing_heading_validation','editorial_and_field_review']}
                if len(matches)==1:
                    prefix=movements[:matches[0]+1]
                    item.update(prefix_action_ids=[a['id'] for a in prefix],
                        prefix_oriented_segments=[copy.deepcopy(s) for a in prefix for s in a['oriented_segments']],
                        prefix_actual_length_m=sum(a['length_m'] for a in prefix),
                        incoming_heading=copy.deepcopy(prefix[-1]['oriented_segments'][-1]),
                        next_movement_id=movements[matches[0]+1]['id'] if matches[0]+1<len(movements) else None)
                handoffs.append(item)
        for index,section in enumerate(route['sections']):
            events=[e for e in story['events'] if e['section_id']==section['section_id']]
            if not any(e['kind']=='checkpoint_pending' for e in events):continue
            last=next(a for a in reversed(section['actions']) if a['kind']=='traverse')
            following=next((a for s in route['sections'][index+1:] for a in s['actions'] if a['kind']=='traverse'),None)
            option=choices[section['section_id']]
            sources=sorted({c['source'] for c in option['reference_choices']})
            category=('reference_available_requires_selection' if any(s in ('native','derived') for s in sources)
                      else 'destination_requires_closing' if 'route_endpoint' in sources
                      else 'no_eligible_reference')
            context={'node_id':section['end_node'],'incoming':last['oriented_segments'][-1],
                     'outgoing':following['oriented_segments'][0] if following else None,'category':category}
            key=digest(context)
            group=checkpoints.setdefault(key,{'context_key':key,'context':copy.deepcopy(context),'occurrences':[],'operational':False})
            moves=[a for a in section['actions'] if a['kind']=='traverse']
            covered={a for e in events if e['text'] and e['stage']=='section_movement' for a in e['action_ids']}
            distance_candidate=all(a['id'] in covered for a in section['actions']) and not sources
            group['occurrences'].append({'route_id':route['route_id'],'pair_id':route['pair_id'],
                'section_id':section['section_id'],'section_index':section['index'],
                'section_actual_length_m':sum(a['length_m'] for a in moves),
                'last_movement':copy.deepcopy(last),'reference_choices':copy.deepcopy(option['reference_choices']),
                'ineligible_references':copy.deepcopy(option['ineligible_references']),
                'distance_closing_candidate':distance_candidate,
                'distance_closing_approved':False,
                'meaning':'Complete calculated instructions are available; this does not prove a perceptible endpoint or authorize confirmation by distance.'})
    groups=sorted(checkpoints.values(),key=lambda g:g['context_key'])
    origins=sorted(departures.values(),key=lambda g:g['context_key'])
    categories=Counter(g['context']['category'] for g in groups for _ in g['occurrences'])
    return {'format':'sigabem.narrative-triage/1','candidate_sha256':digest(candidate),
            'action_plan_sha256':digest(plan),'narrative_sha256':digest(narrative),
            'counts':{'checkpoint_occurrences':sum(len(g['occurrences']) for g in groups),
                'checkpoint_contexts':len(groups),'checkpoint_nodes':len({g['context']['node_id'] for g in groups}),
                'checkpoint_by_category':dict(sorted(categories.items())),
                'distance_closing_candidates':sum(o['distance_closing_candidate'] for g in groups for o in g['occurrences']),
                'initial_orientation_occurrences':sum(len(g['occurrences']) for g in origins),
                'initial_orientation_contexts':len(origins),'departure_handoff_occurrences':len(handoffs)},
            'checkpoints':groups,'initial_orientations':origins,'departure_handoffs':handoffs,
            'sources_modified':False,'approval_granted':False,'operational':False,
            'limitations':['No prose parsing into physical facts','A distance candidate is not a confirmed arrival',
                'Source convergence evidence is not an executable handoff','Context groups preserve directions and all occurrences']}


def render(report):
    c=report['counts'];lines=['TRIAGEM DE CHECKPOINTS E PARTIDAS - SEM ALTERAR ROTEIROS',
        'Relatório diagnóstico; não aprova instruções ou chegada por distância.',
        'Fontes SHA256: '+report['candidate_sha256']+' / '+report['action_plan_sha256']+' / '+report['narrative_sha256'],
        '',f"Checkpoints: {c['checkpoint_occurrences']} ocorrências, {c['checkpoint_contexts']} contextos orientados, {c['checkpoint_nodes']} nós.",
        f"Orientação inicial: {c['initial_orientation_occurrences']} ocorrências, {c['initial_orientation_contexts']} contextos.",
        f"Sobreposição potencial da preparação com o percurso: {c['departure_handoff_occurrences']} ocorrências.",
        'Categorias: '+str(c['checkpoint_by_category']),
        f"Fechamentos candidatos a estudo por distância: {c['distance_closing_candidates']} (não aprovados).",'']
    for g in report['checkpoints']:
        x=g['context'];lines.extend(['CONTEXTO '+g['context_key'],
            'Nó: '+x['node_id']+'; categoria: '+x['category'],
            'Entrada: '+str(x['incoming'])+'; saída: '+str(x['outgoing']),
            'Ocorrências: '+str(len(g['occurrences']))])
        for o in g['occurrences']:
            lines.append('  '+o['route_id']+' / trecho '+str(o['section_index'])+' / '+o['section_id'])
            for r in o['ineligible_references']:
                lines.append('  Referência não elegível: '+r['reference']['entity_id']+'; motivos: '+', '.join(r['reference']['issues']))
                lines.append('  Registro preservado: '+str(r['reference'].get('reference_description','')))
        lines.append('')
    lines.append('PARTIDAS - NÃO INFERIR A ORIENTAÇÃO PELA GEOMETRIA')
    for g in report['initial_orientations']:
        lines.append(str(g['context'])+'; ocorrências: '+str(len(g['occurrences'])))
    lines.append('PREPARAÇÃO E PERCURSO - RECONCILIAÇÃO PENDENTE')
    for h in report['departure_handoffs']:
        lines.append(h['route_id']+' / '+h['text_id']+' / '+h['classification'])
        lines.append('Nó de convergência: '+h['convergence_node_id']+'; distância do prefixo: '+str(h.get('prefix_actual_length_m'))+' m')
        lines.append('Ações candidatas já cobertas: '+str(h.get('prefix_action_ids',[])))
    return '\n'.join(lines)+'\n'


def main():
    import argparse,json
    from pathlib import Path
    from .workspace import Workspace
    parser=argparse.ArgumentParser(description='Triagem somente de leitura de uma narrativa congelada')
    parser.add_argument('--workspace',type=Path,required=True)
    parser.add_argument('--narrative-key',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    workspace=Workspace(args.workspace)
    record=workspace.narrative(args.narrative_key)
    base=workspace.action_plan(record['base_plan_key'])
    plan=workspace.action_review(record['review_key'])['effective_plan'] if record['review_key'] else base['action_plan']
    report=audit(workspace.candidate(base['candidate_key']),plan,record['narrative'])
    args.output.mkdir(parents=True,exist_ok=True)
    for name,value in [('triagem-narrativa.json',json.dumps(report,ensure_ascii=False,indent=2)),('TRIAGEM-NARRATIVA.txt',render(report))]:
        with (args.output/name).open('x',encoding='utf-8') as stream:stream.write(value)
    print(json.dumps(report['counts'],ensure_ascii=True))


if __name__=='__main__':main()
