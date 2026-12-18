"""Read-only work queue over unresolved narrative events; never edits or approves."""
import copy
from collections import Counter
from .config import digest,ConfigurationError
from .narrative_audit import audit

CATEGORIES={
 'no_eligible_reference':('Definir referência de fechamento','Confirmar uma referência perceptível no Editor ou documentar a ausência de marco antes de propor orientação por distância.'),
 'destination_requires_closing':('Definir fechamento no destino','Conferir a porta ou ponto final e o momento do texto de chegada; não substituir por fechamento genérico por distância.'),
 'reference_available_requires_selection':('Escolher referência existente','Conferir a fonte e selecionar a referência; disponibilidade não significa aprovação física.'),
 'departure_missing_native_text':('Cadastrar orientação de saída','Cadastrar o texto de saída no Editor e conferir a orientação inicial conforme o sentido do trajeto.'),
 'departure_requires_orientation_binding':('Vincular orientação inicial','O texto de saída existe, mas não resolve sozinho posição e sentido iniciais; conferir o vínculo explícito ao trajeto.')}


def build(candidate,plan,narrative):
 report=audit(candidate,plan,narrative)
 planned={r['route_id']:r for r in plan['routes']};stories={r['route_id']:(i,r) for i,r in enumerate(narrative['routes'])}
 requests={r['id']:dict(pair_id=p['id'],request=copy.deepcopy(p['request']),alternative_index=i+1) for p in candidate['package']['pairs'] for i,r in enumerate(p['routes'])}
 groups=[]
 for kind,items in (('checkpoint',report['checkpoints']),('departure',report['initial_orientations'])):
  for group in items:
   context=copy.deepcopy(group['context'])
   category=context['category'] if kind=='checkpoint' else ('departure_requires_orientation_binding' if context['departure_texts'] else 'departure_missing_native_text')
   title,decision=CATEGORIES[category];occurrences=[]
   for item in group['occurrences']:
    rid=item['route_id'];route=planned[rid];ri,story=stories[rid]
    section=next(s for s in route['sections'] if s['section_id']==item['section_id']) if kind=='checkpoint' else route['sections'][0]
    matches=[(i,e) for i,e in enumerate(story['events']) if e['kind']==('checkpoint_pending' if kind=='checkpoint' else 'initial_orientation_pending') and (kind=='departure' or e['section_id']==section['section_id'])]
    if len(matches)!=1:raise ConfigurationError('Unresolved occurrence differs from narrative')
    ei,event=matches[0]
    occurrence=copy.deepcopy(item);occurrence.update(requests[rid]);occurrence.update(section_id=section['section_id'],section_index=section['index'],
     target={'pair_id':route['pair_id'],'route_id':rid,'section_id':section['section_id'],'node_id':context['node_id'],'segment_ids':copy.deepcopy(section['segment_ids'])},
     source_event={'pointer':f'/routes/{ri}/events/{ei}','sha256':digest(event),'kind':event['kind']})
    occurrences.append(occurrence)
   groups.append({'id':digest({'kind':kind,'context':context}),'kind':kind,'category':category,'title':title,'decision':decision,
    'context':context,'occurrences':occurrences,'occurrence_count':len(occurrences),'approval_granted':False})
 groups.sort(key=lambda g:(0 if g['kind']=='departure' else 1,-g['occurrence_count'],g['id']))
 bindings=narrative.get('departure_handoffs',[]);handoffs=[]
 for item in report['departure_handoffs']:
  covered=any(b['route_id']==item['route_id'] and b['text_id']==item['text_id'] and b['text_hash']==item['text_hash'] and b['text_revision']==item['text_revision'] and b['convergence_node_id']==item['convergence_node_id'] and b['covered_action_ids']==item.get('prefix_action_ids') for b in bindings)
  handoffs.append({**copy.deepcopy(item),'binding_present':covered,'queue_status':'bound_requires_review' if covered else 'requires_explicit_binding'})
 others=[{'route_id':r['route_id'],'section_id':e['section_id'],'kind':e['kind'],'source_event':{'pointer':f'/routes/{ri}/events/{ei}','sha256':digest(e)}} for ri,r in enumerate(narrative['routes']) for ei,e in enumerate(r['events']) if not e.get('text') and e['kind'] not in ('checkpoint_pending','initial_orientation_pending')]
 counts=Counter(g['category'] for g in groups for _ in g['occurrences'])
 result={'format':'sigabem.narrative-review-queue/1','candidate_sha256':digest(candidate),'action_plan_sha256':digest(plan),'narrative_sha256':digest(narrative),
  'counts':{'events_without_text':sum(g['occurrence_count'] for g in groups)+len(others),'other_events_without_text':len(others),'groups':len(groups),'checkpoint_occurrences':report['counts']['checkpoint_occurrences'],
   'checkpoint_contexts':report['counts']['checkpoint_contexts'],'initial_orientation_occurrences':report['counts']['initial_orientation_occurrences'],
   'initial_orientation_contexts':report['counts']['initial_orientation_contexts'],'by_category':dict(sorted(counts.items())),
   'bound_departure_handoffs':sum(h['binding_present'] for h in handoffs),'unbound_departure_handoffs':sum(not h['binding_present'] for h in handoffs)},
  'groups':groups,'other_unresolved_events':others,'departure_handoffs':handoffs,'sources_modified':False,'approval_granted':False,'operational':False,
  'limitations':['Agrupar não autoriza aplicar o mesmo texto a todas as ocorrências.','Distâncias e evidências permanecem individuais.','Texto aprovado no Editor não declara posição, chegada ou homologação do trajeto.']}
 result['key']=digest(result)
 return result


def render(report):
 c=report['counts'];lines=['FILA AGRUPADA PARA REVISÃO DOS ROTEIROS','Diagnóstico sem alterar textos, mapa, configuração ou aprovações.',
  f"{c['events_without_text']} eventos sem texto em {c['groups']} grupos; {c['checkpoint_occurrences']} fechamentos e {c['initial_orientation_occurrences']} orientações iniciais.",
  f"Partidas já vinculadas: {c['bound_departure_handoffs']}; vínculos pendentes identificados: {c['unbound_departure_handoffs']}.",
  f"Outros eventos sem texto (listados separadamente no JSON): {c['other_events_without_text']}.",
  'Agrupamento não significa aprovação ou substituição coletiva.','']
 for g in report['groups']:
  lines.extend([g['title']+' - '+str(g['occurrence_count'])+' ocorrência(s)','Contexto: '+str(g['context']),g['decision']])
  for o in g['occurrences']:
   lines.append('  '+o['route_id']+' / trecho '+str(o['section_index'])+' / alternativa '+str(o['alternative_index']))
   if 'last_movement' in o:lines.append('  Último deslocamento real: '+str(o['last_movement']['length_m'])+' m. A distância depende desta ocorrência.')
  lines.append('')
 return '\n'.join(lines)+'\n'
