import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from test_metric_continuity import fixture
from test_scripting import add_text,make_candidate
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.adaptation import adapt
from novo_empacotador.narrative import compose_narrative
from novo_empacotador.departure_prose import unspoken_orientation_events
from novo_empacotador.config import ConfigurationError

class DepartureProseTests(unittest.TestCase):
    def fixture(self,approved=True,supplied=True,version='narrative/8'):
        source,candidate,plan=fixture()
        if supplied:
            add_text(source,identifier='exit-o',target='o',purpose='exit_guidance',
                text='Posicione-se com a porta às suas costas.',orientation_basis='facing_out_of_access',
                review_status='approved' if approved else 'draft',fact_check_status='confirmed' if approved else 'unverified',
                reviewed_by='Revisor sintético',reviewed_at='2026-12-09T00:00:00-03:00')
            candidate=make_candidate(source,candidate['package']['configuration']['effective']['configuration'])
            plan=prepare_action_plan(candidate,source)
        story=compose_narrative(candidate,plan,method_version=version)
        return source,candidate,plan,story

    def departure(self,body):
        return next(t for t in body['manifest_fields']['navigation_texts']['entries'] if t['purpose']=='departure_preparation')

    def test_approved_prose_survives_without_losing_heading_review_or_any_event(self):
        s,c,p,n=self.fixture();before=copy.deepcopy([p,n])
        old=adapt(c,p,n,s,method_version='adaptation/8');new=adapt(c,p,n,s,method_version='adaptation/9')
        self.assertIsNone(self.departure(old)['text'])
        self.assertIn('Posicione-se com a porta às suas costas.',self.departure(new)['text'])
        self.assertEqual(new['manifest_fields']['instructions'],old['manifest_fields']['instructions'])
        self.assertEqual(new['manifest_fields']['sections'],old['manifest_fields']['sections'])
        self.assertEqual(len(new['unspoken_departure_events']),1)
        self.assertIn('departure_orientation_requires_review',[b['code'] for b in new['blockers']])
        self.assertEqual(new['coverage']['events_planned'],new['coverage']['events_adapted'])
        self.assertEqual(new['manifest_fields']['navigation_texts']['bindings'],[])
        self.assertTrue(new['export_blocked']);self.assertFalse(new['approval_granted']);self.assertFalse(new['operational'])
        self.assertTrue(all(not r['eligible'] and r['status']=='draft' for r in new['manifest_fields']['routes']))
        self.assertEqual([p,n],before)

    def test_absent_exit_cannot_be_replaced_with_overview_only(self):
        s,c,p,n=self.fixture(supplied=False)
        body=adapt(c,p,n,s,method_version='adaptation/9')
        self.assertIsNone(self.departure(body)['text']);self.assertEqual(body['unspoken_departure_events'],[])
        self.assertIn('phase_text_unresolved',[b['code'] for b in body['blockers']])

    def test_draft_prose_can_be_heard_as_draft_and_is_never_promoted(self):
        s,c,p,n=self.fixture(approved=False)
        body=adapt(c,p,n,s,method_version='adaptation/9');text=self.departure(body)
        self.assertIn('Posicione-se',text['text']);self.assertEqual(text['review_status'],'draft')
        self.assertEqual(text['fact_check_status'],'unverified')
        self.assertIn('source_review_pending',[b['code'] for b in body['blockers']])

    def test_pending_marker_cannot_consume_an_action_or_change_node(self):
        s,c,p,n=self.fixture();route=p['routes'][0]
        for changes in [{'action_ids':['any-action']},{'evidence':{'node_id':'foreign-node'}}]:
            story=copy.deepcopy(n['routes'][0]);event=next(e for e in story['events'] if e['kind']=='initial_orientation_pending');event.update(changes)
            with self.assertRaises(ConfigurationError):unspoken_orientation_events(story,route)

    def test_native_text_must_match_its_pinned_selected_source(self):
        s,c,p,n=self.fixture();story=copy.deepcopy(n['routes'][0])
        event=next(e for e in story['events'] if e['kind']=='native_text' and e['stage']=='before_route')
        event['text']='Outro texto não confirmado.'
        with self.assertRaises(ConfigurationError):unspoken_orientation_events(story,p['routes'][0])

    def test_narrative_7_is_supported_and_legacy_adaptation_7_stays_reproducible(self):
        s,c,p,n=self.fixture(version='narrative/7')
        legacy=adapt(c,p,n,s,method_version='adaptation/7')
        self.assertIsNone(self.departure(legacy)['text'])
        new=adapt(c,p,n,s,method_version='adaptation/9')
        self.assertTrue(self.departure(new)['text'])
        self.assertEqual(adapt(c,p,n,s,method_version='adaptation/7'),legacy)

if __name__=='__main__':unittest.main()
