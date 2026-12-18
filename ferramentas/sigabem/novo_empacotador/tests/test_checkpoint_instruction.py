import copy,sys,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.actions import prepare_action_plan,validate_action_plan
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.reviewing import review_options,normalize_change,edit_key,materialize_review
from novo_empacotador.narrative import compose_narrative
from novo_empacotador.reapplication import analyze_reapplication
from test_reviewing import manual_review
from test_actions import source_shape
from test_scripting import make_candidate,editorial_config
from test_reapplication import unrelated_change
import test_cuts

def closing_change(plan):
    option=review_options(plan)[0];section=option['sections'][-1];choice=next(c for c in section['reference_choices'] if c['source']=='route_endpoint')
    return {'kind':'checkpoint_instruction','route_id':option['route_id'],'section_id':section['section_id'],'reference_token':choice['token'],
            'reference_until':'até a porta do destino sintético','reference_name':'a porta do destino sintético'}

def reviewed(plan,candidate,changes=None):
    review=manual_review(plan,candidate,changes or [closing_change(plan)]);effective=materialize_review(plan,candidate,review)
    return {'key':'a'*64+'-r1','revision':1,'review':review,'effective_plan':effective,'sha256':digest({'review':review,'effective_plan':effective})}

class CheckpointInstructionTests(unittest.TestCase):
    def setUp(self):
        self.source=source_shape();self.doc=editorial_config();self.doc['editorial']['templates']['checkpoint_reference']=['Referência de chegada deste trecho: {reference}.']
        self.doc['editorial']['templates']['continue_until']=['Prossiga {reference_until}.']
        self.candidate=make_candidate(self.source,self.doc);self.plan=prepare_action_plan(self.candidate,self.source)
    def test_final_reference_and_approach_cover_last_movement_once(self):
        saved=reviewed(self.plan,self.candidate);plan=saved['effective_plan'];route=plan['routes'][0];section=route['sections'][-1]
        self.assertFalse(section['checkpoint']['instruction']['physical_approval_granted']);self.assertFalse(section['checkpoint']['selected_reference']['choice']['reference']['physical_reference_confirmed'])
        narrative=compose_narrative(self.candidate,plan);events=narrative['routes'][0]['events'];approach=next(e for e in events if e['kind']=='checkpoint_approach')
        self.assertEqual(approach['text'],'Prossiga até a porta do destino sintético.')
        checkpoint=next(e for e in events if e['kind']=='checkpoint_reference');self.assertEqual(checkpoint['text'],'Referência de chegada deste trecho: a porta do destino sintético.')
        self.assertLess(approach['index'],checkpoint['index']);self.assertEqual(checkpoint['stage'],'await_checkpoint_confirmation')
        self.assertEqual(sum(section['actions'][-1]['id'] in e['action_ids'] for e in events),1)
        self.assertEqual(sum(e['kind']=='confirmation_reminder' for e in events),len(route['sections']))
    def test_manual_action_is_not_overwritten_or_duplicated_by_approach(self):
        section=self.plan['routes'][0]['sections'][-1];action=section['actions'][-1];change={'kind':'action_text','route_id':self.plan['routes'][0]['route_id'],'section_id':section['section_id'],'action_id':action['id'],'text':'Comando sintético já revisado.','presentation':'at_action'}
        plan=reviewed(self.plan,self.candidate,[closing_change(self.plan),change])['effective_plan'];events=compose_narrative(self.candidate,plan)['routes'][0]['events']
        self.assertFalse(any(e['kind']=='checkpoint_approach' for e in events));self.assertEqual(sum(action['id'] in e['action_ids'] for e in events),1)
        self.assertTrue(any(e['text']==change['text'] for e in events));self.assertTrue(any(e['kind']=='checkpoint_reference' for e in events))
    def test_metric_movement_keeps_distance_and_does_not_become_tactile_approach(self):
        source=source_shape(changes={i:{'piso_tatil':False} for i in range(4,8)});doc=copy.deepcopy(self.doc);doc['preparation']={'allow_metric_guidance':True};doc['editorial']['templates']['metric_distance']=['Percorra {distance}.']
        candidate=make_candidate(source,doc);plan=prepare_action_plan(candidate,source);plan=reviewed(plan,candidate)['effective_plan'];events=compose_narrative(candidate,plan)['routes'][0]['events']
        self.assertTrue(any(e['kind']=='metric_movement' for e in events));self.assertFalse(any(e['kind']=='checkpoint_approach' for e in events))
    def test_invalid_grammar_token_fields_and_approval_are_rejected(self):
        base=closing_change(self.plan)
        for delta in ({'reference_until':'o final da rampa'},{'reference_until':'até o final.'},{'reference_name':''},{'reference_name':'x'*501},{'reference_token':'other'},{'approved':True}):
            with self.subTest(delta=delta),self.assertRaises(ConfigurationError):normalize_change(self.plan,{**base,**delta})
    def test_choice_and_instruction_share_one_logical_key(self):
        instruction=closing_change(self.plan);choice={k:v for k,v in instruction.items() if k not in ('reference_until','reference_name')};choice['kind']='checkpoint_choice'
        self.assertEqual(edit_key(choice),edit_key(instruction))
    def test_missing_catalogue_does_not_invent_confirmation_phrase(self):
        doc=copy.deepcopy(self.doc);doc['editorial']['templates'].pop('checkpoint_reference');candidate=make_candidate(self.source,doc);plan=prepare_action_plan(candidate,self.source)
        events=compose_narrative(candidate,reviewed(plan,candidate)['effective_plan'])['routes'][0]['events']
        self.assertTrue(any(e['kind']=='checkpoint_approach' for e in events));self.assertFalse(any(e['kind']=='checkpoint_reference' for e in events))
    def test_validator_rejects_forged_instruction_or_approval(self):
        plan=reviewed(self.plan,self.candidate)['effective_plan']
        for name,value in (('reference_token','wrong'),('physical_approval_granted',True),('reference_name','Outra referência')):
            altered=copy.deepcopy(plan);altered['routes'][0]['sections'][-1]['checkpoint']['instruction'][name]=value
            with self.assertRaises(ConfigurationError):validate_action_plan(altered,self.candidate)
    def test_reapplication_preserves_boundary_and_rejects_changed_local_context(self):
        source=reviewed(self.plan,self.candidate)
        for changed in (False,True):
            target=unrelated_change(self.source)
            if changed:target['segments'][-2]['floor_condition']='Condição sintética diferente'
            candidate=make_candidate(target,self.doc);plan=prepare_action_plan(candidate,target,{self.plan['routes'][0]['route_id']:[0,2,8]})
            report=analyze_reapplication(source,self.plan,self.candidate,self.source,plan,candidate,target)
            self.assertEqual(report['counts']['conflict' if changed else 'compatible'],1)

class CheckpointWorkspaceTests(unittest.TestCase):
    setUp=test_cuts.CutTests.setUp
    tearDown=test_cuts.CutTests.tearDown
    def test_replace_choice_remove_and_restore_history(self):
        base=self.w.prepare_actions(self.key);change=closing_change(base['action_plan']);choice={k:v for k,v in change.items() if k not in ('reference_until','reference_name')};choice['kind']='checkpoint_choice'
        a=self.w.revise_actions(base['key'],0,[choice],'Sintético','Escolher referência')
        b=self.w.revise_actions(base['key'],1,[change],'Sintético','Completar formas de fala');self.assertEqual(len(b['review']['edits']),1)
        self.assertIn('instruction',b['effective_plan']['routes'][0]['sections'][-1]['checkpoint'])
        c=self.w.revise_actions(base['key'],2,[choice],'Sintético','Voltar à escolha sem fechamento');self.assertNotIn('instruction',c['effective_plan']['routes'][0]['sections'][-1]['checkpoint'])
        self.assertEqual(self.w.action_review(a['key']),a);self.assertEqual(self.w.action_review(b['key']),b)
        with self.assertRaises(ConfigurationError):self.w.revise_actions(base['key'],3,[choice,change],'Sintético','Duplicação não permitida')
        self.assertEqual(self.w.action_review_history(base['key'])['latest_revision'],3)
    def test_configuration_binding_reapplies_closing_without_approval(self):
        base=self.w.prepare_actions(self.key);saved=self.w.revise_actions(base['key'],0,[closing_change(base['action_plan'])],'Sintético','Proposta de fechamento')
        config=self.w.configure_manual_source(self.cfg['key'],'Fixar revisão',source_review_key=saved['key']);mapped=self.w.import_map(unrelated_change(self.source));job=self.w.start(mapped['key'],config['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(700):
            done=self.w.job(job['key'])
            if done['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done);manifest=self.w.generation(done['candidate_key'])['generation'];self.assertEqual(manifest['counts']['applied'],1)
        review=self.w.action_review(manifest['review_key']);self.assertFalse(review['effective_plan']['routes'][0]['sections'][-1]['checkpoint']['instruction']['physical_approval_granted'])
