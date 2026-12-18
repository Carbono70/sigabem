import copy,sys,unittest,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'novo_empacotador/tests'))
from test_metric_continuity import fixture
from test_reviewing import manual_review
from novo_empacotador.reviewing import materialize_review
from novo_empacotador.narrative import compose_narrative,validate_narrative
from novo_empacotador.adaptation import adapt
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.manual_landmark_commands import preserve

class ManualLandmarkCommands(unittest.TestCase):
    def edited(self):
        source,candidate,plan=fixture()
        route=plan['routes'][0];section=route['sections'][0]
        action=next(a for a in section['actions'] if a['kind']=='traverse')
        change={'kind':'action_text','route_id':route['route_id'],'section_id':section['section_id'],'action_id':action['id'],'text':'Caminhe cerca de 30 passos pelo piso liso.','presentation':'at_action'}
        reviewed=materialize_review(plan,candidate,manual_review(plan,candidate,[change]))
        return source,candidate,plan,reviewed,change

    def test_manual_command_survives_with_every_action_once(self):
        source,candidate,base,plan,change=self.edited();before=copy.deepcopy(plan)
        story=compose_narrative(candidate,plan,method_version='narrative/8')
        self.assertTrue(validate_narrative(story,plan,candidate))
        events=story['routes'][0]['events'];matches=[e for e in events if e['text']==change['text']]
        self.assertEqual(len(matches),1)
        self.assertEqual(matches[0]['action_ids'],[change['action_id']])
        self.assertIn('manual_landmark_commands',matches[0]['evidence'])
        self.assertFalse(matches[0]['operational']);self.assertFalse(story['operational'])
        self.assertEqual(plan,before)
        old=compose_narrative(candidate,plan,method_version='narrative/7')
        self.assertNotIn(change['text'],[e['text'] for e in old['routes'][0]['events']])

    def test_no_edits_matches_legacy_except_method_name(self):
        source,candidate,plan=fixture()
        old=compose_narrative(candidate,plan,method_version='narrative/7')
        new=compose_narrative(candidate,plan,method_version='narrative/8')
        new['method_version']='narrative/7'
        self.assertEqual(new,old)

    def test_adaptation_preserves_text_and_requires_matching_method(self):
        source,candidate,base,plan,change=self.edited()
        story=compose_narrative(candidate,plan,method_version='narrative/8')
        adapted=adapt(candidate,plan,story,source,method_version='adaptation/8')
        self.assertTrue(any(i.get('text')==change['text'] for i in adapted['manifest_fields']['instructions']))
        self.assertTrue(adapted['export_blocked']);self.assertFalse(adapted['operational'])
        with self.assertRaises(ConfigurationError):adapt(candidate,plan,story,source,method_version='adaptation/7')

    def test_cannot_move_an_edit_across_a_landmark_or_lose_coverage(self):
        actions=[{'id':'a','manual_override':{}}]
        actions[0]['manual_override']={'change':{'text':'human'}}
        event={'id':'old','action_ids':['a'],'offset':0,'stage':'section_movement','evidence':{}}
        with self.assertRaises(ConfigurationError):preserve([event],actions,1,2)
        event['offset']=1;event['action_ids']=['a','foreign']
        with self.assertRaises(ConfigurationError):preserve([event],actions,1,2)
        with self.assertRaises(ConfigurationError):preserve([],actions,1,2)

    def test_warning_is_preserved_before_the_edited_movement(self):
        source,candidate,plan=fixture(change=(2,{'vehicle_crossing':True}))
        route=plan['routes'][0];section=route['sections'][0]
        action=next(a for a in section['actions'] if a['kind']=='traverse')
        change={'kind':'action_text','route_id':route['route_id'],'section_id':section['section_id'],'action_id':action['id'],'text':'Comando de campo preservado.','presentation':'at_action'}
        reviewed=materialize_review(plan,candidate,manual_review(plan,candidate,[change]))
        old=compose_narrative(candidate,reviewed,method_version='narrative/7')
        new=compose_narrative(candidate,reviewed,method_version='narrative/8')
        warnings=lambda n:[(e['kind'],e['text'],e['offset']) for r in n['routes'] for e in r['events'] if e['kind'] in ('warning','tactile_gap_approach','arrival_approach')]
        self.assertTrue(warnings(old));self.assertEqual(warnings(new),warnings(old))

    def test_workspace_selects_8_and_preserves_legacy_and_draft_gates(self):
        from novo_empacotador.workspace import Workspace
        source,candidate,plan=fixture()
        with tempfile.TemporaryDirectory() as directory:
            w=Workspace(directory);meta=candidate['package']['map'];ck='a'*32;pk='b'*64
            mk=digest(meta['id'])[:32]+f"-r{meta['revision']}"
            w._write('maps',mk,{'key':mk,'snapshot':source,'sha256':digest(source)})
            w._write('candidates',ck,{'key':ck,'candidate':candidate,'sha256':digest(candidate)})
            w._write('action_plans',pk,{'key':pk,'candidate_key':ck,'action_plan':plan,'sha256':digest(plan)})
            old=w.prepare_narrative(pk)
            route=plan['routes'][0];section=route['sections'][0];action=next(a for a in section['actions'] if a['kind']=='traverse')
            change={'kind':'action_text','route_id':route['route_id'],'section_id':section['section_id'],'action_id':action['id'],'text':'Caminhe 30 passos.','presentation':'at_action'}
            revision=w.revise_actions(pk,0,[change],'Revisor sintético','Comando explícito de teste')
            story=w.prepare_narrative(pk,revision['key'])
            self.assertEqual(story['narrative']['method_version'],'narrative/8')
            self.assertEqual(w.narrative(old['key']),old)
            adapted=w.prepare_adaptation(story['key'])
            self.assertEqual(adapted['adaptation']['method_version'],'adaptation/9')
            self.assertEqual(w.adaptation(adapted['key']),adapted)
            prepared=w.prepare_package(adapted['key'],'synthetic-manual-landmarks','0.1.0','interface_test')['preparation']
            self.assertFalse(prepared['approval_granted']);self.assertTrue(prepared['export_blocked'])

if __name__=='__main__':unittest.main()
