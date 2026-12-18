"""Read-only real-source audit; diagnostic N route does not override curation."""
import copy,json
from pathlib import Path
import core,editorial,guidance_transitions as gt,localities
from route_network import build_graph,feature_alternative

ROOT=Path(__file__).resolve().parents[4]/'dados/empacotador'
def audit(project_id):
    file=ROOT/'projects'/(project_id+'.json');raw=file.read_bytes();p=json.loads(raw);s=p['source']['snapshot'];graph,_,edges,_=build_graph(s)
    pois={x['id']:x for x in s['pois']};origin='final/GRG-FINAL-POI-GRA-NO-023';bcg='final/GRG-FINAL-POI-GRA-NO-017';dest='final/GRG-FINAL-POI-GRA-NO-012'
    choices=core.candidates(p,origin,bcg);variants=[]
    for c in choices:
        if c.get('access_variant') not in ('ramp','stairs'):continue
        r=core.add_route(p,origin,bcg,c['segment_ids'],'BCG — '+c['access_variant'])
        variants.append({'variant':c['access_variant'],'distance_m':c['distance_m'],'warning':c['warning'],'sections':r['sections'],'ready':r['ready']})
    forced=copy.deepcopy(edges)
    for e in forced.values():e['audit_required_434']=e.get('number')==434 and e.get('number_namespace','route')=='route'
    start='node:'+pois[origin]['source_node_id'];end='node:'+pois[dest]['source_node_id'];candidate=feature_alternative(graph,forced,start,end,'audit_required_434')
    n_report={'diagnostic_only':True,'curation_overridden':False,'connected':bool(candidate)}
    if candidate:
        node=start;path=[]
        for sid in candidate['edges']:
            e=edges[sid];core.require(node in (e['a'],e['b']),'Auditoria com desconexão.');forward=node==e['a'];node=e['b'] if forward else e['a']
            path.append({'id':sid,'number':e['number'],'forward':forward,'end_node':node,'length_m':e['length_m']})
        core.require(node==end,'Auditoria não termina na chegada explícita.')
        r={'id':core.uid(),'origin':origin,'destination':dest,'title':'Sondagem gráfica N via434 (sem liberar curadoria)','path':path,'segment_ids':candidate['edges'],'sections':[],'instructions':{},'overview':'','farewell':'','ready':False}
        editorial.suggest(p,r)
        sections=[x for x in r['sections'] if any(edges[sid].get('number') in (434,436) for sid in x['segment_ids'])]
        n_report.update(sections=sections,route_actions=r['editorial']['route_actions'],segment_numbers=[x['number'] for x in path],instructions_434_436={str(edges[sid]['number']):v for sid,v in r['instructions'].items() if edges[sid].get('number') in (434,436)})
        n_report['434_436_grouped']=any([edges[sid]['number'] for sid in sec['segment_ids']][-2:]==[434,436] for sec in sections)
        n_report['group_numbers']=[[edges[sid]['number'] for sid in sec['segment_ids']] for sec in sections]
    arrivals=[{'id':e['id'],'target_id':e['target_id'],'text':e['text'],'review_status':e['review_status'],'source_refs':e['source_refs']} for e in p.get('navigation_texts',{}).get('entries',[]) if e['purpose']=='arrival_guidance' and e['target_type']=='access']
    native=gt.native_preview(p)
    core.require(file.read_bytes()==raw,'Auditoria alterou projeto de origem.')
    report={'source_revision':s['revision'],'project_id':project_id,'source_sha256':p['source']['sha256'],'source_project_unchanged':True,'bcg_variants':variants,'n_via_434':n_report,'arrivals':arrivals,'native_transitions':len(native),'native_operational':sum(x['eligible_for_binding'] for x in native),'pics_connection':pois['final/GRG-FINAL-POI-GRA-NO-033'].get('source_node_id')}
    core.save_json(ROOT/('real-route-actions-r'+str(s['revision'])+'.json'),report)
    return report
if __name__=='__main__':
    import sys
    r=audit(sys.argv[1]);print(json.dumps({'revision':r['source_revision'],'source_unchanged':r['source_project_unchanged'],'bcg':[(x['variant'],x['distance_m']) for x in r['bcg_variants']],'n_connected':r['n_via_434']['connected'],'n_sections':[{**{k:v for k,v in s.items() if k in ('text','distance_m','guidance_method')},'segment_count':len(s['segment_ids'])} for s in r['n_via_434'].get('sections',[])],'arrival_drafts':len(r['arrivals']),'pics_connection':r['pics_connection']},ensure_ascii=True))
