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
from novo_empacotador.actions import prepare_action_plan,validate_action_plan
from novo_empacotador.reviewing import materialize_review,normalize_change,edit_key,review_options,METHOD
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.workspace import Workspace,Conflict
from novo_empacotador.server import make_server
from test_actions import close_shape,fixture_toml
from test_scripting import make_candidate,editorial_config,add_text,add_reference

def fixture():
    s=close_shape();s['segments'][3]['rampa']=True
    for segment in s['segments']:next(e for e in s['editor_records'] if e['id']==segment['id'])['data']=copy.deepcopy(segment)
    add_text(s,'arrival-one');add_text(s,'arrival-two');add_reference(s,offset=4)
    candidate=make_candidate(s);plan=prepare_action_plan(candidate,s)
    return s,candidate,plan

def action_change(plan):
    route=plan['routes'][0];section=route['sections'][0];action=next(a for a in section['actions'] if a['kind']=='turn')
    return {'kind':'action_text','route_id':route['route_id'],'section_id':section['section_id'],'action_id':action['id'],
            'text':'Vire à direita na referência indicada.','classification':'right','presentation':'at_action'}

def manual_review(plan,candidate,changes):
    entries=[{'key':edit_key(c),'change':c,'actor':'Revisor sintético','reason':'Ajuste sintético documentado','created_at':'2026-11-19T12:00:00+00:00','introduced_revision':1} for c in changes]
    return {'format':METHOD,'base_plan_key':'a'*64,'base_plan_sha256':digest(plan),'candidate_sha256':digest(candidate),
            'revision':1,'parent_revision':0,'parent_sha256':None,'actor':'Revisor sintético','reason':'Ajuste sintético documentado',
            'created_at':'2026-11-19T12:00:00+00:00','operations':[{'operation':'set','before':None,'after':e} for e in entries],'edits':entries}

class ReviewTests(unittest.TestCase):
    def test_action_override_keeps_geometry_and_retires_conflicting_group(self):
        _,c,plan=fixture();before=copy.deepcopy(plan);change=action_change(plan)
        reviewed=materialize_review(plan,c,manual_review(plan,c,[change]));section=reviewed['routes'][0]['sections'][0]
        action=next(a for a in section['actions'] if a['id']==change['action_id'])
        self.assertEqual(action['classification'],'right');self.assertEqual(action['geometry']['classification'],'left')
        self.assertEqual(plan,before);self.assertTrue(section['superseded_clips'])
        self.assertTrue(any(p['code']=='manual_group_recomposition_required' for p in reviewed['routes'][0]['manual_pending']))
        clip=next(x for x in section['action_clips'] if x['kind']=='manual_action_text')
        self.assertEqual(clip['text'],change['text']);self.assertEqual(clip['offset'],action['offset'])
        self.assertTrue(validate_action_plan(reviewed,c));self.assertFalse(reviewed['operational'])
    def test_presentation_can_be_anticipated_only_to_section_start(self):
        _,c,p=fixture();change=action_change(p);change['presentation']='section_start'
        out=materialize_review(p,c,manual_review(p,c,[change]))
        self.assertEqual(next(x for x in out['routes'][0]['sections'][0]['action_clips'] if x['kind']=='manual_action_text')['offset'],0)
        change['presentation']='after_action'
        with self.assertRaises(ConfigurationError):normalize_change(p,change)
    def test_native_checkpoint_selection_does_not_approve_it(self):
        _,c,p=fixture();target=review_options(p)[0]['sections'][0];choice=next(x for x in target['reference_choices'] if x['source']=='native')
        change={'kind':'checkpoint_choice','route_id':p['routes'][0]['route_id'],'section_id':target['section_id'],'reference_token':choice['token']}
        out=materialize_review(p,c,manual_review(p,c,[change]));checkpoint=out['routes'][0]['sections'][0]['checkpoint']
        self.assertEqual(checkpoint['status'],'requires_review');self.assertEqual(checkpoint['selected_reference']['status'],'selected_for_review')
        self.assertEqual(out['approval']['field'],'not_evaluated')
    def test_derived_checkpoint_choice_is_not_physical_evidence(self):
        _,c,p=fixture();target=review_options(p)[0]['sections'][0];choice=next(x for x in target['reference_choices'] if x['source']=='derived')
        change={'kind':'checkpoint_choice','route_id':p['routes'][0]['route_id'],'section_id':target['section_id'],'reference_token':choice['token']}
        out=materialize_review(p,c,manual_review(p,c,[change]));selected=out['routes'][0]['sections'][0]['checkpoint']['selected_reference']
        self.assertFalse(selected['choice']['reference']['physical_reference_confirmed'])
    def test_stale_native_reference_cannot_be_selected(self):
        s,c,p=fixture();next(e for e in s['editor_records'] if e['id']=='transition')['data']['anchors']['from']['segment_revision']=99
        c=make_candidate(s);p=prepare_action_plan(c,s);target=review_options(p)[0]['sections'][0]
        self.assertFalse(any(x['source']=='native' for x in target['reference_choices']));self.assertTrue(target['ineligible_references'])
    def test_ambiguous_native_text_is_explicitly_chosen_without_rewriting(self):
        _,c,p=fixture();route=review_options(p)[0];slot=next(s for s in route['text_slots'] if s['slot']['purpose']=='arrival_guidance' and s['slot']['scope']=='locality')
        self.assertEqual(len(slot['choices']),2);choice=slot['choices'][1]
        change={'kind':'text_choice','route_id':route['route_id'],'slot_token':slot['slot_token'],'text_token':choice['token']}
        out=materialize_review(p,c,manual_review(p,c,[change]));texts=out['routes'][0]['native_texts']
        selected=next(e for e in texts['inventory'] if e['selected'])
        self.assertEqual(selected['record'],choice['record']);self.assertEqual(next(s for s in texts['slots'] if s['selected_text_id']==choice['entity_id'])['status'],'selected_by_manual_review')
    def test_wrong_scope_and_unknown_fields_are_rejected(self):
        _,_,p=fixture();change=action_change(p)
        for delta in ({'route_id':'other'},{'section_id':'other'},{'action_id':'other'},{'operational':True},{'text':''},{'classification':'teleport'}):
            with self.subTest(delta=delta),self.assertRaises(ConfigurationError):normalize_change(p,{**change,**delta})
        with self.assertRaises(ConfigurationError):normalize_change(p,{'kind':'text_choice','route_id':p['routes'][0]['route_id'],'slot_token':'missing','text_token':'missing'})
    def test_disabled_metric_guidance_cannot_be_bypassed_by_manual_text(self):
        s=close_shape();s['segments'][3]['piso_tatil']=False;doc=editorial_config();doc['preparation']={'allow_metric_guidance':False}
        c=make_candidate(s,doc);p=prepare_action_plan(c,s);r=p['routes'][0];section=next(sec for sec in r['sections'] if any(a.get('mode')=='metric_guidance' for a in sec['actions']))
        action=next(a for a in section['actions'] if a.get('mode')=='metric_guidance')
        change={'kind':'action_text','route_id':r['route_id'],'section_id':section['section_id'],'action_id':action['id'],'text':'Siga pela passagem.','presentation':'at_action'}
        with self.assertRaises(ConfigurationError):materialize_review(p,c,manual_review(p,c,[change]))
    def test_duplicate_or_wrong_base_edits_are_rejected(self):
        _,c,p=fixture();change=action_change(p);review=manual_review(p,c,[change,change])
        with self.assertRaises(ConfigurationError):materialize_review(p,c,review)
        review=manual_review(p,c,[change]);review['base_plan_sha256']='0'*64
        with self.assertRaises(ConfigurationError):materialize_review(p,c,review)

class ReviewWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.w=Workspace(self.temp.name);s,_,_=fixture();m=self.w.import_map(s);cfg=self.w.import_configuration(fixture_toml(editorial_config()))
        job=self.w.start(m['key'],cfg['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(300):
            done=self.w.job(job['key'])
            if done['status'] not in {'queued','running'}:break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done)
        self.base=self.w.prepare_actions(done['candidate_key']);self.change=action_change(self.base['action_plan'])
    def tearDown(self):self.temp.cleanup()
    def save(self,revision,changes):return self.w.revise_actions(self.base['key'],revision,changes,'Revisor sintético','Motivo registrado')
    def test_revisions_restore_original_keep_history_and_reject_stale_save(self):
        before=self.w._path('action_plans',self.base['key']).read_bytes();first=self.save(0,[self.change]);first_bytes=self.w._path('action_reviews',first['key']).read_bytes()
        with self.assertRaises(Conflict):self.save(0,[self.change])
        second=self.save(1,[{'kind':'remove','edit_key':first['review']['edits'][0]['key']}])
        self.assertEqual(second['review']['edits'],[]);self.assertEqual(second['review']['parent_sha256'],first['sha256'])
        self.assertEqual(self.w._path('action_reviews',first['key']).read_bytes(),first_bytes)
        self.assertEqual(self.w._path('action_plans',self.base['key']).read_bytes(),before)
        self.assertEqual(second['effective_plan']['routes'][0]['sections'][0]['action_clips'],self.base['action_plan']['routes'][0]['sections'][0]['action_clips'])
        self.assertEqual(self.w.action_review_history(self.base['key'])['latest_revision'],2)
    def test_actor_reason_and_invalid_batch_do_not_write_partial_revision(self):
        with self.assertRaises(ConfigurationError):self.w.revise_actions(self.base['key'],0,[self.change],'','reason')
        with self.assertRaises(ConfigurationError):self.save(0,[self.change,{**self.change,'action_id':'missing'}])
        self.assertEqual(self.w.action_review_history(self.base['key'])['latest_revision'],0)
    def test_http_review_roundtrip_and_hash_tampering(self):
        server=make_server(self.w);thread=threading.Thread(target=server.serve_forever);thread.start()
        try:
            url=f'http://127.0.0.1:{server.server_port}'
            body={'base_plan_key':self.base['key'],'expected_revision':0,'changes':[self.change],'actor':'Revisor sintético','reason':'Revisão HTTP sintética'}
            req=urllib.request.Request(url+'/api/revise-actions',data=json.dumps(body).encode(),headers={'X-SigaBem-Local':'1','Content-Type':'application/json'})
            record=json.load(urllib.request.urlopen(req));self.assertEqual(record,json.load(urllib.request.urlopen(url+'/api/action-reviews/'+record['key'])))
            self.assertEqual(json.load(urllib.request.urlopen(url+'/api/action-review-history/'+self.base['key']))['latest_revision'],1)
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
            self.assertEqual(error.exception.code,409)
            path=self.w._path('action_reviews',record['key']);mutated=json.loads(path.read_text(encoding='utf-8'));mutated['effective_plan']['operational']=True;path.write_text(json.dumps(mutated),encoding='utf-8')
            with self.assertRaises(ConfigurationError):self.w.action_review(record['key'])
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
