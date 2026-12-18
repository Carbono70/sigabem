"""Enumerate actual directed graph approaches; diagnostic probes, never navigation."""
import copy,json
from pathlib import Path
import core,editorial,guidance_transitions as gt
from route_network import build_graph

ROOT=Path(__file__).resolve().parents[4]/'dados/empacotador'
def audit(project_id):
    file=ROOT/'projects'/(project_id+'.json');original=file.read_bytes();p=json.loads(original);snapshot=p['source']['snapshot']
    graph,_,edges,_=build_graph(snapshot);nodes=set()
    for sid,e in edges.items():
        if e.get('number_namespace','route')=='route' and e.get('number') in (433,434,436,437,438,439,440):nodes.update((e['a'],e['b']))
    natives=gt.native_preview(p)
    for n in natives:
        for a in n['record']['anchors'].values():
            e=edges.get(a['segment_id'])
            if e and a['fraction'] in (0,1):nodes.add(e['a'] if a['fraction']==0 else e['b'])
    cases=[]
    for node in sorted(nodes):
        adjacent=graph.get(node,[])
        for u,before_id,_ in adjacent:
            for v,after_id,_ in adjacent:
                if before_id==after_id:continue
                before=edges[before_id];after=edges[after_id];bf=before['b']==node;af=after['a']==node
                probe=copy.deepcopy(p)
                probe['source']['snapshot']['pois'] +=[{'id':'probe-start','name':'início da aproximação cartográfica','source_node_id':u.removeprefix('node:')},
                                                       {'id':'probe-end','name':'fim da saída cartográfica','source_node_id':v.removeprefix('node:')}]
                path=[{'id':before_id,'number':before.get('number'),'forward':bf,'end_node':node,'length_m':before['length_m']},
                      {'id':after_id,'number':after.get('number'),'forward':af,'end_node':v,'length_m':after['length_m']}]
                r={'id':core.uid(),'origin':'probe-start','destination':'probe-end','title':'Sondagem diagnóstica','path':path,'segment_ids':[before_id,after_id],
                   'sections':[],'instructions':{},'overview':'','farewell':'','ready':False}
                editorial.suggest(probe,r);action=r['editorial']['route_actions'][0]
                silent=not any(action[k] for k in ('maneuver','mode_change','condition_change','alert'))
                if silent:core.require(not r['instructions'][before_id]['confirmable'] and len(r['sections'])==1,'Nó silencioso recebeu checkpoint.')
                matches=[]
                for n in natives:
                    a=n['record']['anchors']['from'];b=n['record']['anchors']['to']
                    if (a['segment_id'],b['segment_id'],a['direction'],b['direction'])==(before_id,after_id,'forward' if bf else 'reverse','forward' if af else 'reverse'):matches.append(n['id'])
                cases.append({'node':node,'from_segment':before_id,'from_number':before.get('number'),'from_forward':bf,'to_segment':after_id,'to_number':after.get('number'),'to_forward':af,
                              'action':action,'silent_continuity':silent,'checkpoint_at_node':r['instructions'][before_id]['confirmable'],'section_count':len(r['sections']),
                              'outgoing_draft_text':r['instructions'][after_id]['text'],'native_records':matches})
    core.require(file.read_bytes()==original,'Auditoria alterou projeto real.')
    report={'source_revision':snapshot['revision'],'project_id':project_id,'source_sha256':p['source']['sha256'],'diagnostic_probes_only':True,'creates_source_points':False,
            'source_project_unchanged':True,'node_count':len(nodes),'directed_case_count':len(cases),'native_pair_gaps':sum(not c['native_records'] for c in cases),
            'silent_continuities':sum(c['silent_continuity'] for c in cases),'cases':cases,'native_logic_approved_current':sum(n['logic_approved_current'] for n in natives),
            'native_operational':sum(n['eligible_for_binding'] for n in natives)}
    core.save_json(ROOT/('approach-coverage-r'+str(snapshot['revision'])+'.json'),report)
    return report
if __name__=='__main__':
    import sys
    r=audit(sys.argv[1]);print(json.dumps({**{k:v for k,v in r.items() if k!='cases'},'case_444_440':[c for c in r['cases'] if (c['from_number'],c['to_number'])==(444,440)]},ensure_ascii=True))
