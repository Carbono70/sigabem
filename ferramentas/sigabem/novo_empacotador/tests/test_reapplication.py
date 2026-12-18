import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import urllib.error
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import digest,ConfigurationError
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.reviewing import materialize_review,review_options,edit_key
from novo_empacotador.reapplication import analyze_reapplication
from novo_empacotador.workspace import Workspace,Conflict
from novo_empacotador.server import make_server
from test_reviewing import fixture,action_change,manual_review
from test_scripting import make_candidate,editorial_config
from test_actions import fixture_toml

def source_review(plan,candidate):
    r=review_options(plan)[0];section=r['sections'][0];slot=next(s for s in r['text_slots'] if len(s['choices'])>1)
    changes=[action_change(plan),{'kind':'checkpoint_choice','route_id':r['route_id'],'section_id':section['section_id'],
        'reference_token':next(c['token'] for c in section['reference_choices'] if c['source']=='native')},
        {'kind':'text_choice','route_id':r['route_id'],'slot_token':slot['slot_token'],'text_token':slot['choices'][1]['token']}]
    review=manual_review(plan,candidate,changes);effective=materialize_review(plan,candidate,review)
    return {'key':'a'*64+'-r1','revision':1,'review':review,'effective_plan':effective,'sha256':digest({'review':review,'effective_plan':effective})}

def unrelated_change(snapshot):
    target=copy.deepcopy(snapshot);target['revision']=2;target['nodes'].update(far_a=[1.,1.],far_b=[1.001,1.001])
    edge=copy.deepcopy(target['segments'][0]);edge.update(id='far',nodeA='far_a',nodeB='far_b',rampa=False)
    edge['geometry']={'type':'LineString','coordinates':[[1.,1.],[1.001,1.001]]}
    target['segments'].append(edge)
    return target

class ReapplicationTests(unittest.TestCase):
    def setUp(self):self.s,self.c,self.p=fixture();self.review=source_review(self.p,self.c)
    def compare(self,snapshot=None,doc=None,target_review=None):
        target=snapshot or self.s;candidate=make_candidate(target,doc);plan=prepare_action_plan(candidate,target)
        return analyze_reapplication(self.review,self.p,self.c,self.s,plan,candidate,target,target_review),plan,candidate
    def test_unrelated_map_and_configuration_changes_preserve_compatible_edits(self):
        doc=editorial_config();doc['revision']=2;doc['editorial']['variation']['seed']=999
        report,_,_=self.compare(unrelated_change(self.s),doc)
        self.assertEqual(report['counts'],{'compatible':3,'already_present':0,'conflict':0})
        self.assertFalse(report['application_performed']);self.assertFalse(report['approval_transferred'])
    def test_cosmetic_style_does_not_invalidate_unchanged_physical_context(self):
        target=copy.deepcopy(self.s);target['revision']=2;target['segments'][0].update(color='#123456',width=9,rev=99)
        report,_,_=self.compare(target)
        self.assertEqual(report['counts']['compatible'],3)
    def test_local_floor_change_has_dependency_evidence(self):
        target=copy.deepcopy(self.s);target['revision']=2;target['segments'][0]['piso']='Piso sintético alterado'
        report,_,_=self.compare(target)
        action=next(r for r in report['rows'] if r['kind']=='action_text')
        self.assertEqual(action['status'],'conflict');self.assertTrue(action['dependency_differences'])
    def test_new_local_branch_is_not_treated_as_unrelated(self):
        target=copy.deepcopy(self.s);target['revision']=2;target['nodes']['branch']=[.0001,-.0001]
        edge=copy.deepcopy(target['segments'][0]);edge.update(id='branch-edge',nodeA='n1',nodeB='branch',rampa=False)
        edge['geometry']={'type':'LineString','coordinates':[target['nodes']['n1'],target['nodes']['branch']]};target['segments'].append(edge)
        report,_,_=self.compare(target)
        row=next(r for r in report['rows'] if r['kind']=='action_text');self.assertEqual(row['reason_code'],'local_map_dependencies_changed')
        self.assertTrue(any(d['dependency']=='segment:branch-edge' for d in row['dependency_differences']))
    def test_different_project_is_not_matched_by_identical_labels_or_ids(self):
        target=copy.deepcopy(self.s);target['project_id']='other-native-map'
        report,_,_=self.compare(target)
        self.assertEqual({r['reason_code'] for r in report['rows']},{'different_map_project'})
    def test_resegmentation_conflicts_for_action_instead_of_moving_it(self):
        doc=editorial_config();doc['sections']['target_segments']=2
        report,_,_=self.compare(doc=doc)
        self.assertEqual(next(r for r in report['rows'] if r['kind']=='action_text')['status'],'conflict')
    def test_changed_native_text_revision_is_not_substituted(self):
        target=copy.deepcopy(self.s);target['revision']=2
        text=next(e for e in target['editor_records'] if e['id']=='arrival-two');text['rev']+=1;text['data']['record']['revision']+=1
        report,_,_=self.compare(target)
        self.assertEqual(next(r for r in report['rows'] if r['kind']=='text_choice')['reason_code'],'native_text_changed_or_no_longer_eligible')
    def test_changed_reference_version_is_not_substituted(self):
        target=copy.deepcopy(self.s);target['revision']=2;next(e for e in target['editor_records'] if e['id']=='transition')['rev']+=1
        report,_,_=self.compare(target)
        self.assertEqual(next(r for r in report['rows'] if r['kind']=='checkpoint_choice')['reason_code'],'reference_changed_stale_or_no_longer_eligible')
    def test_changed_oriented_path_is_not_retargeted_by_nearby_geometry(self):
        target=copy.deepcopy(self.s);edge=target['segments'][1];old=edge['id'];edge['id']='different-native-id'
        target['editor_records']=[e for e in target['editor_records'] if e['id']!=old]
        report,_,_=self.compare(target)
        self.assertEqual({r['reason_code'] for r in report['rows']},{'oriented_route_or_endpoint_context_changed'})
    def test_existing_identical_edits_are_noops_and_different_edits_conflict(self):
        report,_,_=self.compare(target_review=self.review);self.assertEqual(report['counts']['already_present'],3)
        other=copy.deepcopy(self.review);next(e for e in other['review']['edits'] if e['change']['kind']=='action_text')['change']['text']='Outro ajuste local.'
        report,_,_=self.compare(target_review=other)
        self.assertEqual(report['counts']['conflict'],1);self.assertEqual(report['counts']['already_present'],2)

class ReapplicationWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.w=Workspace(self.temp.name);self.s,self.c,self.p=fixture()
        m=self.w.import_map(self.s);cfg=self.w.import_configuration(fixture_toml(editorial_config()))
        self.source=self.generate(m,cfg)
        source=source_review(self.source['action_plan'],self.w.candidate(self.source['candidate_key']))
        changes=[e['change'] for e in source['review']['edits']]
        self.saved=self.w.revise_actions(self.source['key'],0,changes,'Autor original sintético','Correções originais')
        target=self.w.import_map(unrelated_change(self.s));next_cfg=self.w.revise_configuration(cfg['key'],{'editorial.variation.seed':123},'Next candidate')
        self.target=self.generate(target,next_cfg)
    def tearDown(self):self.temp.cleanup()
    def generate(self,map_record,config):
        job=self.w.start(map_record['key'],config['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(300):
            done=self.w.job(job['key'])
            if done['status'] not in {'queued','running'}:break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done);return self.w.prepare_actions(done['candidate_key'])
    def preview(self):return self.w.preview_reapplication(self.saved['key'],self.target['key'])
    def test_apply_creates_new_review_with_source_and_applier_provenance(self):
        original=self.w._path('action_plans',self.target['key']).read_bytes();report=self.preview()
        self.assertEqual(report,self.preview());self.assertEqual(report['report']['counts']['compatible'],3)
        result=self.w.apply_reapplication(report['key'],[r['id'] for r in report['report']['rows']],'Aplicador sintético','Reaplicar os ajustes compatíveis')
        self.assertEqual(result['revision'],1);self.assertEqual(len(result['review']['edits']),3)
        for entry in result['review']['edits']:
            self.assertEqual(entry['actor'],'Aplicador sintético');self.assertEqual(entry['reapplication']['source_actor'],'Autor original sintético')
            self.assertEqual(entry['reapplication']['source_review_key'],self.saved['key'])
        self.assertEqual(self.w.action_review(result['key']),result)
        self.assertFalse(result['effective_plan']['operational']);self.assertEqual(self.w._path('action_plans',self.target['key']).read_bytes(),original)
        with self.assertRaises(Conflict):self.w.apply_reapplication(report['key'],[r['id'] for r in report['report']['rows']],'Aplicador','Repetir prévia antiga')
        refreshed=self.preview();self.assertEqual(refreshed['report']['counts']['already_present'],3)
    def test_selection_is_explicit_and_partial_application_preserves_other_source_edits(self):
        report=self.preview();row=next(r for r in report['report']['rows'] if r['kind']=='text_choice')
        result=self.w.apply_reapplication(report['key'],[row['id']],'Aplicador sintético','Apenas a escolha textual')
        self.assertEqual(len(result['review']['edits']),1);self.assertEqual(len(self.saved['review']['edits']),3)
        self.assertEqual(self.preview()['report']['counts'],{'compatible':2,'already_present':1,'conflict':0})
    def test_destination_conflict_does_not_overwrite_local_work(self):
        change=action_change(self.target['action_plan']);change['text']='Comando local do destino.'
        before=self.w.revise_actions(self.target['key'],0,[change],'Revisor local','Manter correção local')
        report=self.preview();self.assertEqual(report['report']['counts']['conflict'],1)
        selected=[r['id'] for r in report['report']['rows'] if r['status']=='compatible']
        result=self.w.apply_reapplication(report['key'],selected,'Aplicador sintético','Reaplicar só as escolhas compatíveis')
        self.assertEqual(next(e for e in result['review']['edits'] if e['change']['kind']=='action_text'),before['review']['edits'][0])
    def test_removed_source_edit_is_not_propagated_as_deletion(self):
        report=self.preview();result=self.w.apply_reapplication(report['key'],[r['id'] for r in report['report']['rows']],'Aplicador sintético','Reaplicar')
        removed=self.w.revise_actions(self.source['key'],1,[{'kind':'remove','edit_key':self.saved['review']['edits'][0]['key']}],'Autor original','Retirar um ajuste na origem')
        report=self.w.preview_reapplication(removed['key'],self.target['key'])
        self.assertEqual(report['report']['counts']['already_present'],2)
        self.assertEqual(len(self.w.action_review(result['key'])['review']['edits']),3)
    def test_stale_preview_and_ineligible_selection_are_atomic(self):
        report=self.preview();change=action_change(self.target['action_plan'])
        self.w.revise_actions(self.target['key'],0,[change],'Revisor local','Nova revisão concorrente')
        with self.assertRaises(Conflict):self.w.apply_reapplication(report['key'],[report['report']['rows'][0]['id']],'Aplicador','Prévia antiga')
        report=self.preview()
        with self.assertRaises(ConfigurationError):self.w.apply_reapplication(report['key'],['not-a-row'],'Aplicador','Seleção inválida')
        self.assertEqual(self.w.action_review_history(self.target['key'])['latest_revision'],1)
    def test_map_corruption_after_preview_prevents_application(self):
        report=self.preview();plan=self.target['action_plan'];map_key=digest(plan['map']['id'])[:32]+f"-r{plan['map']['revision']}"
        path=self.w._path('maps',map_key);data=json.loads(path.read_text(encoding='utf-8'));data['snapshot']['segments'][0]['piso']='Adulteração sintética';path.write_text(json.dumps(data),encoding='utf-8')
        with self.assertRaises(ConfigurationError):self.w.apply_reapplication(report['key'],[report['report']['rows'][0]['id']],'Aplicador','Não aplicar snapshot alterado')
        self.assertEqual(self.w.action_review_history(self.target['key'])['latest_revision'],0)
    def test_reapplied_provenance_survives_later_manual_revision_and_restore(self):
        report=self.preview();first=self.w.apply_reapplication(report['key'],[r['id'] for r in report['report']['rows']],'Aplicador sintético','Reaplicar')
        action=next(e for e in first['review']['edits'] if e['change']['kind']=='action_text')
        second=self.w.revise_actions(self.target['key'],1,[{'kind':'remove','edit_key':action['key']}],'Revisor local','Restaurar somente o comando')
        self.assertEqual(len(second['review']['edits']),2)
        self.assertTrue(all(e['reapplication']['source_review_key']==self.saved['key'] for e in second['review']['edits']))
        self.assertEqual(self.w.action_review(second['key']),second)
    def test_http_sources_preview_apply_and_raw_export(self):
        server=make_server(self.w);thread=threading.Thread(target=server.serve_forever);thread.start()
        try:
            url=f'http://127.0.0.1:{server.server_port}'
            def post(path,body):return json.load(urllib.request.urlopen(urllib.request.Request(url+path,data=json.dumps(body).encode(),headers={'X-SigaBem-Local':'1','Content-Type':'application/json'})))
            sources=json.load(urllib.request.urlopen(url+'/api/reapplication-sources'));self.assertEqual(sources[0]['key'],self.saved['key'])
            report=post('/api/reapplications/preview',{'source_review_key':self.saved['key'],'destination_plan_key':self.target['key']})
            self.assertEqual(report,json.load(urllib.request.urlopen(url+'/api/reapplications/'+report['key'])))
            result=post('/api/reapplications/apply',{'report_key':report['key'],'row_ids':[r['id'] for r in report['report']['rows']],'actor':'Aplicador HTTP','reason':'Importar ajustes compatíveis'})
            self.assertEqual(result,json.load(urllib.request.urlopen(url+'/api/action-reviews/'+result['key'])))
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
