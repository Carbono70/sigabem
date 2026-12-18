import unittest
import map_references as refs
from unittest.mock import patch

class MapReferencesTests(unittest.TestCase):
    def snapshot(self):
        return {'node_metadata':{},'locality_context':{'records':[{'id':'alert/1','rev':3,'data':{'symbol':'tactile_alert','junction_node_id':'n','alert_kind':'t','inference':{'branches':3,'sources':[{'id':'a'},{'id':'b'},{'id':'c'}]},'inference_method':{'physical_installation':'unknown'}}}]}}
    def test_explicit_feature_is_used_without_promoting_installation(self):
        s=self.snapshot();r=refs.reference(s,refs.catalog(s),'node:n','a','b')
        self.assertEqual(r['text'],'bifurcação');self.assertEqual(r['physical_installation'],'unknown');self.assertEqual(r['source_id'],'alert/1')
    def test_nearby_or_unrelated_edges_do_not_match(self):
        s=self.snapshot();self.assertIsNone(refs.reference(s,refs.catalog(s),'node:other','a','b'));self.assertIsNone(refs.reference(s,refs.catalog(s),'node:n','a','unrelated'))
    def test_explicit_technical_connection_veto_is_preserved(self):
        s=self.snapshot();s['node_metadata']['n']={'connection_semantics':{'physical_reference':'none_declared'}}
        self.assertIsNone(refs.reference(s,refs.catalog(s),'node:n','a','b'))
    def test_dismissed_alert_is_not_announced(self):
        s=self.snapshot();s['node_metadata']['n']={'tactile_alert_review':{'status':'not_applicable'}}
        self.assertIsNone(refs.reference(s,refs.catalog(s),'node:n','a','b'))

class InterfaceDraftTests(unittest.TestCase):
    def test_physical_requirements_remain_blocking_except_explicit_interface_draft(self):
        import core
        from test_project_workflow import project
        p=project();issue={'route_id':'route','segment_id':'segment','issue':'physical_connection_review_pending'}
        with patch('guidance_transitions.route_requirements',return_value=[issue]):
            normal=core.validate(p,_skip_workflow=True)
            draft=core.validate(p,_skip_workflow=True,interface_test_only=True)
        self.assertTrue(any('physical_connection_review_pending' in e for e in normal['errors']))
        self.assertFalse(any('physical_connection_review_pending' in e for e in draft['errors']))
        self.assertTrue(any('physical_connection_review_pending' in e for e in draft['warnings']))
        self.assertEqual(draft['pending_guidance_review'],[issue])
