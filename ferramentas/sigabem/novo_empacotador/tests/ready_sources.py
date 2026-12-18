"""Fictitious ready sources; no recording generation or real-world approval."""
import copy,time,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.workspace import Workspace,set_toml
from novo_empacotador.editorial_review import inventory as editorial_inventory
from novo_empacotador.reviewing import review_options
from novo_empacotador.config import digest
from test_access_choices import source
from test_actions import fixture_toml
from test_scripting import editorial_config,add_text


def ready_workspace(folder):
    w=Workspace(folder);s=source();s['pois']=[p for p in s['pois'] if p['id'] in ('a1','b1')];s['access_services']=[];s['editor_records']=[]
    for edge in s['segments']:
     edge['geometry']={'type':'LineString','coordinates':[s['nodes'][edge['nodeA']],s['nodes'][edge['nodeB']]]}
     edge['tatil_interrupcoes']=False
     s['editor_records'].append({'id':edge['id'],'kind':'feature','rev':1,'data':copy.deepcopy(edge)})
    for point in s['pois']:
     point.update(origin=True,destination=True,access_service_ids=['service-'+point['id']])
     point['source_metadata']={'access_suitability':{'visual':{'status':'suitable','note':'Fato inteiramente fictício para teste.','reviewed_at':'2026-11-22T12:00:00Z'}}}
     s['access_services'].append({'id':'service-'+point['id'],'from':point['id'],'to':point['served_locality_ids'][0],'review_status':'confirmed','mode':'direct','priority':'primary'})
     s['editor_records'].append({'id':point['id'],'kind':'feature','rev':1,'data':{'geometry':{'type':'Point','coordinates':s['nodes'][point['source_node_id']]}}})
    for local in s['localities']:s['editor_records'].append({'id':local['id'],'kind':'source','rev':1,'data':{'type':'locality_record',**local}})
    add_text(s,'synthetic-arrival','B','arrival_guidance',review_status='approved',fact_check_status='confirmed',reviewed_by='Fictício',reviewed_at='2026-11-22T12:00:00Z',evidence_refs=['Fonte fictícia'])
    add_text(s,'synthetic-departure','A','exit_guidance',review_status='approved',fact_check_status='confirmed',reviewed_by='Fictício',reviewed_at='2026-11-22T12:00:00Z',evidence_refs=['Fonte fictícia'])
    m=w.import_map(s);text=fixture_toml(editorial_config())
    for section,key,value in [('sections','max_length_m',100),('selection','mode','explicit'),('selection','locality_ids',['A','B']),('accesses','choice_policy','best_ranked_access'),('accesses','unknown_suitability_policy','require_review'),('guidance.missing_information','default_action','report_only')]:text=set_toml(text,section,key,value)
    c=w.import_configuration(text);job=w.start(m['key'],c['key'],[{'origin_id':'a1','destination_id':'b1','origin_locality_id':'A','destination_locality_id':'B'}])
    while w.job(job['key'])['status'] in ('queued','running'):time.sleep(.01)
    done=w.job(job['key']);assert done['status']=='completed',done
    plan=w.prepare_actions(done['candidate_key']);route=plan['action_plan']['routes'][0];opts=review_options(plan['action_plan'])[0]
    changes=[{'kind':'initial_orientation','route_id':route['route_id'],'departure_token':opts['departure']['token'],'text':'Na referência fictícia de partida, posicione-se de frente para o caminho tátil.','basis':'Conferência exclusivamente sintética da partida.'}]
    for section in opts['sections']:
     choice=section['reference_choices'][-1]
     changes.append({'kind':'checkpoint_instruction','route_id':route['route_id'],'section_id':section['section_id'],'reference_token':choice['token'],'reference_until':'até a referência fictícia de chegada','reference_name':'a referência fictícia de chegada'})
    action_review=w.revise_actions(plan['key'],0,changes,'Revisor fictício','Ajustes exclusivamente sintéticos')
    story=w.prepare_narrative(plan['key'],action_review['key']);adapt=w.prepare_adaptation(story['key']);items=editorial_inventory(adapt['adaptation'])
    missing=[i for i in items if not i['text']];assert not missing,missing
    edits=[{'item_id':i['id'],'status':'approved','note':'Texto fictício conferido em linguagem, sequência e contexto.','evidence':['Registro de teste'],'checks':{'language':True,'sequence':True,'factual_context':True}} for i in items]
    e=w.save_editorial_review(adapt['key'],0,edits,'Revisor fictício','Aprovação apenas da fixture')
    p=w.prepare_package(adapt['key'],'synthetic-non-audio-finalization','1','guidance',editorial_review_key=e['key'])
    ctx=w.package_review_context(p['key'],0,100)
    review_changes=[{'finding_id':i['id'],'status':'reviewed','note':'Conferência fictícia de conteúdo/campo; não se refere a um local real.','evidence':['Registro fictício para teste']} for i in ctx['items'] if i['level']=='require_review']
    r=w.revise_package_review(p['key'],0,review_changes,'Revisor fictício','Concluir os requisitos da fixture')
    return w,p,r
