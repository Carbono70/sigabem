"""Read-only readiness inventory for the new packager; never migrates map data."""
from collections import Counter
import editor_navigation_texts


def report(state):
    issues=[]
    def add(entity_id,field,policy,message,action='segment'):
        issues.append({'entity_id':entity_id,'field':field,'policy':policy,'message':message,'action':action})
    entities={e['id']:e for e in state['entities'] if not e.get('deleted')}
    nodes={e['id'] for e in entities.values() if e.get('kind')=='node'}
    segments=[e for e in entities.values() if e.get('kind')=='feature' and e['data'].get('type')=='route' and e['data'].get('rua') is not True]
    for e in segments:
        d=e['data'];eid=e['id']
        if d.get('caminho') is False:continue
        for field in ('nodeA','nodeB'):
            if d.get(field) not in nodes:add(eid,field,'require_resolution','Extremo sem vínculo nativo ao grafo; proximidade não cria conexão.')
        if d.get('rampa') is True and d.get('escada') is True:
            add(eid,'segment_kind','require_resolution','Um segmento não pode ser simultaneamente rampa e escada. Revise a classificação ou a divisão no mapa.')
        if d.get('piso_tatil') not in (True,False) or type(d.get('piso_tatil')) is not bool:
            add(eid,'piso_tatil','require_resolution','Informe se todo este segmento possui piso tátil. Mudança de presença exige divisão no mapa.')
        if d.get('rampa') is True and d.get('slope_direction') not in ('forward','reverse'):
            add(eid,'slope_direction','require_resolution','Defina o sentido da subida da rampa: A → B ou B → A.')
        if d.get('rampa') is True or d.get('escada') is True:
            for end in ('a','b'):
                field='warning_tactile_paving_'+end
                if type(d.get(field)) is not bool:add(eid,field,'require_review','Alerta tátil no extremo '+end.upper()+' não informado; um extremo não confirma o outro.')
        if d.get('escada') is True and (type(d.get('step_count')) is not int or d['step_count']<1):
            add(eid,'step_count','require_review','Informe a quantidade de degraus para distinguir degrau isolado de escadaria.')
        if d.get('piso_tatil') is False and type(d.get('vehicle_crossing')) is not bool:
            add(eid,'vehicle_crossing','report_only','Passagem de veículos não informada. Revise as regras de rua/faixa e os acessos de estacionamento.','vehicles')
        for field in ('floor_condition','tactile_condition'):
            if field=='tactile_condition' and d.get('piso_tatil') is not True:continue
            if not d.get(field):add(eid,field,'report_only','Condição '+('dos blocos táteis' if field=='tactile_condition' else 'do piso de suporte')+' não informada; são informações distintas.')
    catalog=editor_navigation_texts.catalog(state)
    for target in catalog['targets']:
        if not target['selected']:continue
        for message in target['issues']:add(target['id'],'navigation_texts','require_review',message,'texts')
        if target['type']=='access':
            d=entities[target['id']]['data']
            if (d.get('navigation_node_id') or d.get('node_id')) not in nodes:
                add(target['id'],'navigation_node_id','require_resolution','Acesso sem nó nativo de navegação. Confirme o vínculo no Editor.','access')
    return {'format':'sigabem.editor-packager-readiness/1','project_id':state['project']['id'],
            'project_revision':state['project']['revision'],'read_only':True,'physical_approval_granted':False,
            'segment_count':len(segments),'issues':issues,'counts':dict(Counter(i['policy'] for i in issues)),
            'policy_scope':'Diagnóstico do cadastro; prevalecem as políticas da configuração congelada de cada candidato.'}
