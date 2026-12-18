"""Endpoint observations; no physical fact is inferred from legacy flags or geometry."""
import copy

PREFIX='warning_tactile_paving'

def validate(data,entities,fail):
    for field in [PREFIX,PREFIX+'_a',PREFIX+'_b']:
        if field in data and data[field] is not None and not isinstance(data[field],bool):
            raise fail('Alerta tátil deve ser sim, não ou não informado: '+field)
    for end in ['a','b']:
        field=PREFIX+'_'+end
        if field in data or field+'_evidence' in data:
            if data.get('type')!='route':raise fail('Alerta A/B exige segmento.')
        if field+'_evidence' in data and not isinstance(data[field+'_evidence'],str):raise fail('Evidência de alerta deve ser texto.')
    link=data.get(PREFIX+'_association')
    if link is not None:
        if not isinstance(link,dict) or link.get('scope') not in {'A','B','occurrence'}:raise fail('Escopo do alerta pontual inválido.')
        if data.get('geometry',{}).get('type')!='Point':raise fail('Associação de alerta exige ocorrência pontual.')
        target=entities.get(link.get('segment_id'))
        if not target or target.get('deleted') or target['kind']!='feature' or target['data'].get('type')!='route':raise fail('Percurso do alerta inexistente ou removido.')
        if data.get('crosswalk_id') and (data['crosswalk_id']!=link['segment_id'] or link['scope'] not in {'occurrence',data.get('crosswalk_endpoint')}):raise fail('Associação de alerta conflita com o vínculo existente do rebaixamento.')

def expand(changes,current,fail):
    """Exact coordinate-order reversal: preserve the same observed physical ends.

    A route traversal in reverse does not edit the map and needs no mutation.
    Ordinary moved/rotated geometry is not a coordinate-order reversal.
    """
    plan={c['id']:copy.deepcopy(c) for c in changes};reversed_ids=set()
    for id,c in plan.items():
        old=current.get(id);d=c.get('data',{});before=(old or {}).get('data',{})
        if c.get('deleted') or d.get('type')!='route' or before.get('type')!='route':continue
        points=before.get('geometry',{}).get('coordinates',[])
        if len(points)<2 or points==list(reversed(points)) or d.get('geometry',{}).get('coordinates')!=list(reversed(points)):continue
        reversed_ids.add(id)
        if all(d.get(k)==before.get(k) for k in ['nodeA','nodeB']):
            for key,other in [('nodeA','nodeB'),('nodeB','nodeA')]:
                if other in before:d[key]=before[other]
                else:d.pop(key,None)
        if d.get('slope_direction')==before.get('slope_direction') and d.get('slope_direction') in {'forward','reverse'}:
            d['slope_direction']='reverse' if d['slope_direction']=='forward' else 'forward'
        for suffix in ['', '_evidence']:
            keys=[PREFIX+'_a'+suffix,PREFIX+'_b'+suffix]
            prior={k:before[k] for k in keys if k in before};proposed={k:d[k] for k in keys if k in d}
            swapped={keys[1-i]:before[k] for i,k in enumerate(keys) if k in before}
            if proposed==prior:
                for k in keys:d.pop(k,None)
                d.update(copy.deepcopy(swapped))
            elif proposed!=swapped:raise fail('Ao inverter A/B, preserve as observações dos extremos; edite as condições em operação separada.')
    for id,old in current.items():
        c=plan.get(id);d=(c or old).get('data',{});link=d.get(PREFIX+'_association')
        previous=old['data'].get(PREFIX+'_association')
        if (c or old).get('deleted'):continue
        needs_link=link and link.get('segment_id') in reversed_ids and link.get('scope') in {'A','B'} and link==previous
        needs_curb=d.get('crosswalk_id') in reversed_ids and d.get('crosswalk_endpoint')==old['data'].get('crosswalk_endpoint') and d.get('crosswalk_endpoint') in {'A','B'}
        if needs_link or needs_curb:
            if not c:
                c={**copy.deepcopy(old),'expected_rev':old['rev']};plan[id]=c
            if needs_link:c['data'][PREFIX+'_association']['scope']='B' if link['scope']=='A' else 'A'
            if needs_curb:c['data']['crosswalk_endpoint']='B' if d['crosswalk_endpoint']=='A' else 'A'
    return list(plan.values())
