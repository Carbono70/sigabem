import copy,unittest
from route_presentation_rules import estimated_distance,route_title

class EstimatedDistanceTests(unittest.TestCase):
    def test_short_routes_never_become_zero_or_ten(self):
        for value in (0,.1,6.28,9.99):self.assertEqual(estimated_distance(value),'menos de 10 metros')
    def test_rounds_nearest_ten_with_half_up(self):
        for value,expected in ((10,10),(14.9,10),(15,20),(25,30),(237.8,240),(362.8,360),(365,370),(1000,1000)):
            self.assertEqual(estimated_distance(value),f'aproximadamente {expected} metros')
    def test_rejects_invalid_estimates(self):
        for value in (-1,float('nan'),float('inf')):
            with self.assertRaises(ValueError):estimated_distance(value)
    def test_canonical_title_separators(self):
        self.assertEqual(route_title('Bloco A','Bloco M','alternativa 1'),'Bloco A → Bloco M · alternativa 1')

class PresentationIntegrationTests(unittest.TestCase):
    def test_new_locality_routes_have_correct_separators(self):
        from test_project_workflow import project,through_descriptions
        p=project();through_descriptions(p)
        self.assertTrue(p['routes'])
        for r in p['routes']:
            self.assertIn(' → ',r['title']);self.assertIn(' · ',r['title'])
            self.assertNotIn('â†’',r['title']);self.assertNotIn('Â·',r['title'])
    def test_summary_and_overview_share_rule_without_rewriting_existing_data(self):
        import route_presentations
        from test_navigation_texts import NavigationTextsTests
        fixture=NavigationTextsTests();fixture.setUp();p,r=fixture.p,fixture.r
        r['path']=[{**x,'length_m':362.8/len(r['path'])} for x in r['path']]
        before=copy.deepcopy(p)
        route_presentations.propose(p,r['id'])
        for purpose in ('alternative_summary','journey_overview'):
            entry=next(e for e in p['navigation_texts']['entries'] if e['purpose']==purpose and e['target_id']==r['id'])
            self.assertIn('aproximadamente 360 metros',entry['text']);self.assertNotIn('362,8',entry['text'])
            self.assertEqual(entry['generator'],'route-presentation-v3')
        self.assertEqual(p['routes'],before['routes']);self.assertEqual(p['source'],before['source']);self.assertEqual(p['audio'],before['audio'])
        existing=copy.deepcopy(p['navigation_texts']);route_presentations.propose(p,r['id']);self.assertEqual(p['navigation_texts'],existing)
    def test_initial_structured_overview_uses_short_route_rule(self):
        import visual_workflow
        from test_project_workflow import project,through_descriptions
        p=project();through_descriptions(p);r=p['routes'][0]
        r['path']=[{**x,'length_m':6/len(r['path'])} for x in r['path']]
        visual_workflow.describe_new_route(p,r)
        self.assertIn('menos de 10 metros',r['overview']);self.assertNotIn('aproximadamente 6',r['overview'])
    def test_distance_rule_is_visible_in_route_rules(self):
        import preparation_rules
        row=next(r for r in preparation_rules.inventory() if r['id']=='estimated-route-distance')
        self.assertEqual(row['stage'],'trajetos');self.assertTrue(row['structural'])
