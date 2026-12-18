import copy,json,sys,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.actions import prepare_action_plan,validate_action_plan
from novo_empacotador.reviewing import departure_context,review_options,normalize_change,materialize_review,edit_key
from novo_empacotador.reapplication import analyze_reapplication
from novo_empacotador.narrative import compose_narrative
from test_reviewing import fixture,manual_review
from test_reapplication import unrelated_change
from test_scripting import make_candidate,add_text
import test_cuts

def orientation_change(plan):
    departure=review_options(plan)[0]['departure']
    return {'kind':'initial_orientation','route_id':departure['route_id'],'departure_token':departure['token'],
            'text':'Na entrada sintética, posicione-se com a porta às costas, voltado para o início do piso tátil.',
            'basis':'Referência sintética descrita para este acesso; conferir em campo.'}

def reviewed(plan,candidate):
    review=manual_review(plan,candidate,[orientation_change(plan)])
    effective=materialize_review(plan,candidate,review)
    return {'key':'a'*64+'-r1','revision':1,'review':review,'effective_plan':effective,'sha256':digest({'review':review,'effective_plan':effective})}

class OrientationTests(unittest.TestCase):
    def setUp(self):self.source,self.candidate,self.plan=fixture()
    def test_orientation_is_route_scoped_and_does_not_change_geometry_or_actions(self):
        before=copy.deepcopy(self.plan);saved=reviewed(self.plan,self.candidate);route=saved['effective_plan']['routes'][0]
        self.assertEqual(self.plan,before)
        self.assertEqual([s['actions'] for s in route['sections']],[s['actions'] for s in self.plan['routes'][0]['sections']])
        self.assertEqual(route['initial_orientation']['departure']['first_oriented_segment'],self.candidate['package']['pairs'][0]['routes'][0]['oriented_segments'][0])
        self.assertFalse(route['initial_orientation']['physical_approval_granted']);self.assertTrue(validate_action_plan(saved['effective_plan'],self.candidate))
        self.assertFalse(any(p['code']=='initial_user_orientation_requires_review' for p in route['pending']))
        self.assertTrue(any(p['code']=='initial_orientation_requires_editorial_and_field_review' for p in route['manual_pending']))
    def test_narrative_preserves_instruction_and_keeps_basis_unspoken(self):
        effective=reviewed(self.plan,self.candidate)['effective_plan'];out=compose_narrative(self.candidate,effective);events=out['routes'][0]['events']
        initial=next(e for e in events if e['kind']=='initial_orientation');change=orientation_change(self.plan)
        self.assertEqual(initial['text'],change['text']);self.assertEqual(initial['evidence']['basis'],change['basis'])
        self.assertFalse(any(e['kind']=='initial_orientation_pending' for e in events));self.assertFalse(any(e['text']==change['basis'] for e in events))
        self.assertEqual(initial['stage'],'before_route');self.assertFalse(out['operational'])
    def test_invalid_target_token_basis_or_approval_fields_are_rejected(self):
        original=orientation_change(self.plan)
        for delta in ({'departure_token':'other'},{'route_id':'other'},{'text':''},{'basis':''},{'basis':'x'*2001},{'text':'x'*4001},{'approved':True},{'section_id':'anything'}):
            with self.subTest(delta=delta),self.assertRaises(ConfigurationError):normalize_change(self.plan,{**original,**delta})
    def test_reverse_departure_does_not_accept_forward_token(self):
        reverse=make_candidate(self.source,reverse=True);plan=prepare_action_plan(reverse,self.source);change=orientation_change(self.plan);change['route_id']=plan['routes'][0]['route_id']
        with self.assertRaises(ConfigurationError):normalize_change(plan,change)
        self.assertEqual(departure_context(plan['routes'][0])['first_oriented_segment']['direction'],'reverse')
    def test_validator_rejects_forged_departure_or_physical_approval(self):
        saved=reviewed(self.plan,self.candidate)['effective_plan']
        for kind in ('node','approval','text'):
            changed=copy.deepcopy(saved);initial=changed['routes'][0]['initial_orientation']
            if kind=='node':initial['departure']['node_id']='another'
            elif kind=='approval':initial['physical_approval_granted']=True
            else:initial['text']='Texto divergente do ajuste'
            with self.assertRaises(ConfigurationError):validate_action_plan(changed,self.candidate)
    def compare(self,target,doc=None,cuts=None):
        candidate=make_candidate(target,doc);plan=prepare_action_plan(candidate,target,cuts)
        report=analyze_reapplication(reviewed(self.plan,self.candidate),self.plan,self.candidate,self.source,plan,candidate,target)
        return report,plan,candidate
    def test_reapplication_survives_unrelated_changes_and_new_cuts(self):
        target=unrelated_change(self.source);report,_,_=self.compare(target)
        self.assertEqual(report['counts'],{'compatible':1,'already_present':0,'conflict':0})
        rid=self.plan['routes'][0]['route_id'];positions=sorted({0,2,*[a['end_offset'] for s in self.plan['routes'][0]['sections'] for a in s['actions'] if a['kind']=='traverse']})
        report,_,_=self.compare(self.source,cuts={rid:positions})
        self.assertEqual(report['counts']['compatible'],1)
    def test_native_departure_text_or_local_map_changes_block_reapplication(self):
        for kind in ('text','edge','branch'):
            target=copy.deepcopy(self.source);target['revision']=2
            if kind=='text':add_text(target,'new-exit',target='loc-o',purpose='exit_guidance')
            elif kind=='edge':target['segments'][0]['floor_condition']='Nova condição sintética'
            else:
                edge=copy.deepcopy(target['segments'][0]);edge.update(id='branch',nodeA='n0',nodeB='new');target['nodes']['new']=[.00001,.00001];edge['geometry']['coordinates']=[target['nodes']['n0'],target['nodes']['new']];target['segments'].append(edge)
            with self.subTest(kind=kind):
                report,_,_=self.compare(target);self.assertEqual(report['counts']['conflict'],1);self.assertEqual(report['rows'][0]['reason_code'],'local_map_dependencies_changed')
    def test_existing_different_destination_orientation_is_preserved(self):
        change=orientation_change(self.plan);change['text']='Outra instrução sintética para revisar.'
        review=manual_review(self.plan,self.candidate,[change]);effective=materialize_review(self.plan,self.candidate,review)
        destination={'revision':1,'review':review,'effective_plan':effective,'sha256':digest({'review':review,'effective_plan':effective})}
        report=analyze_reapplication(reviewed(self.plan,self.candidate),self.plan,self.candidate,self.source,self.plan,self.candidate,self.source,destination)
        self.assertEqual(report['rows'][0]['reason_code'],'destination_has_different_adjustment')
    def test_manual_departure_text_selection_is_part_of_orientation_dependencies(self):
        source=copy.deepcopy(self.source);add_text(source,'exit-one',target='loc-o',purpose='exit_guidance');add_text(source,'exit-two',target='loc-o',purpose='exit_guidance')
        candidate=make_candidate(source);plan=prepare_action_plan(candidate,source);option=review_options(plan)[0]
        slot=next(s for s in option['text_slots'] if s['slot']['purpose']=='exit_guidance' and len(s['choices'])==2)
        choice={'kind':'text_choice','route_id':option['route_id'],'slot_token':slot['slot_token'],'text_token':slot['choices'][0]['token']}
        manual=manual_review(plan,candidate,[choice]);effective=materialize_review(plan,candidate,manual)
        target={'revision':1,'review':manual,'effective_plan':effective,'sha256':digest({'review':manual,'effective_plan':effective})}
        report=analyze_reapplication(reviewed(plan,candidate),plan,candidate,source,plan,candidate,source,target)
        self.assertEqual(report['rows'][0]['reason_code'],'local_map_dependencies_changed')
        self.assertTrue(any(d['dependency']=='departure_texts' for d in report['rows'][0]['dependency_differences']))

class OrientationWorkspaceTests(unittest.TestCase):
    setUp=test_cuts.CutTests.setUp
    tearDown=test_cuts.CutTests.tearDown
    change=test_cuts.CutTests.change
    def test_save_remove_restore_history_and_narrative(self):
        base=self.w.prepare_actions(self.key);change=orientation_change(base['action_plan'])
        saved=self.w.revise_actions(base['key'],0,[change],'Autor sintético','Definir posicionamento para revisão')
        narrative=self.w.prepare_narrative(base['key'],saved['key']);self.assertTrue(any(e['kind']=='initial_orientation' for e in narrative['narrative']['routes'][0]['events']))
        removed=self.w.revise_actions(base['key'],1,[{'kind':'remove','edit_key':edit_key(change)}],'Autor sintético','Retirar proposta')
        self.assertNotIn('initial_orientation',removed['effective_plan']['routes'][0]);self.assertEqual(self.w.action_review(saved['key']),saved)
        self.assertEqual(self.w.narrative(narrative['key']),narrative)
        restored=self.w.revise_actions(base['key'],2,[change],'Autor sintético','Restaurar proposta')
        self.assertEqual(restored['effective_plan']['routes'][0]['initial_orientation']['text'],change['text'])
    def test_cut_plan_requires_explicit_reapplication(self):
        base=self.w.prepare_actions(self.key);saved=self.w.revise_actions(base['key'],0,[orientation_change(base['action_plan'])],'Autor sintético','Proposta inicial')
        cut=self.change();self.assertNotIn('initial_orientation',self.w.action_plan(cut['action_plan_key'])['action_plan']['routes'][0])
        preview=self.w.preview_reapplication(saved['key'],cut['action_plan_key']);self.assertEqual(preview['report']['counts']['compatible'],1)
        applied=self.w.apply_reapplication(preview['key'],[preview['report']['rows'][0]['id']],'Autor sintético','Reaplicar após conferir dependências')
        self.assertIn('initial_orientation',applied['effective_plan']['routes'][0]);self.assertIn('reapplication',applied['review']['edits'][0])
    def test_configuration_binding_reapplies_orientation_without_approval(self):
        base=self.w.prepare_actions(self.key);saved=self.w.revise_actions(base['key'],0,[orientation_change(base['action_plan'])],'Autor sintético','Proposta inicial')
        bound=self.w.configure_manual_source(self.cfg['key'],'Fixar orientação sintética',source_review_key=saved['key'])
        mapped=self.w.import_map(unrelated_change(self.source));job=self.w.start(mapped['key'],bound['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(700):
            done=self.w.job(job['key'])
            if done['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done)
        result=self.w.generation(done['candidate_key'])['generation']
        self.assertEqual(result['counts']['applied'],1)
        automatic=self.w.action_review(result['review_key']);initial=automatic['effective_plan']['routes'][0]['initial_orientation']
        self.assertEqual(automatic['review']['actor'],'novo_empacotador:auto');self.assertFalse(initial['physical_approval_granted'])
