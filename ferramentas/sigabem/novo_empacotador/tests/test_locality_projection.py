"""Native Editor extraction is the fixture; no actual map data is used."""
import copy
import json
import unittest
import time
import test_editor_library as fixture
from novo_empacotador.locality_projection import project_localities
from novo_empacotador.config import digest, ConfigurationError
import test_cuts


class LocalityProjectionTests(fixture.EditorFixture, unittest.TestCase):
    def source(self):return self.lib.import_snapshot('current',2)
    def project(self, source=None, selected=None, requests=()):
        return project_localities(source or self.source(), {'unit1','other'} if selected is None else selected, requests)
    def codes(self, result):return {i['code'] for i in result['issues']}

    def test_native_shared_access_unit_and_building_service_are_preserved(self):
        result=self.project();self.assertEqual(result['status'],'ready',result['issues'])
        contract=result['contract'];self.assertEqual({l['id'] for l in contract['localities']},{'unit1','building','other'})
        self.assertEqual({(s['locality_id'],s['poi_id']) for s in contract['services']},{('unit1','access'),('building','access'),('other','target')})
        self.assertEqual(next(s for s in contract['services'] if s['locality_id']=='unit1')['via_building_id'],'building')

    def test_unselected_units_do_not_enter_and_ancestors_are_not_destinations(self):
        result=self.project();rows={r['id']:r for r in result['contract']['localities']}
        self.assertNotIn('unit2',rows);self.assertEqual(rows['building']['destination_selection'],'excluded')
        self.assertFalse(rows['building']['direct_selection']);self.assertTrue(rows['unit1']['direct_selection'])
        self.assertEqual(result['contract']['unit_groups'],[{'locality_id':'building','unit_ids':['unit1'],'allow_parent_access':False}])

    def test_multiple_selected_units_keep_shared_door_and_distinct_context(self):
        result=self.project(selected={'unit1','unit2','other'});self.assertEqual(result['status'],'ready')
        services=result['contract']['services'];self.assertEqual(sum(s['poi_id']=='access' for s in services),3)
        self.assertEqual(sum(a['poi_id']=='access' for a in result['contract']['accesses']),1)

    def test_empty_explicit_selection_never_expands_to_map_defaults(self):
        result=self.project(selected=set());self.assertEqual(result['selected_ids'],[])
        self.assertEqual(result['contract']['localities'],[])

    def test_unknown_or_unavailable_route_access_does_not_become_available(self):
        for value in ('unknown','unavailable'):
            source=self.source();point=next(p for p in source['pois'] if p['id']=='access');point['access_availability']=value
            result=self.project(source);self.assertEqual(result['status'],'blocked')
            self.assertEqual(next(a for a in result['contract']['accesses'] if a['poi_id']=='access')['availability'],value)

    def test_unknown_navigation_permission_is_not_false_or_true(self):
        source=self.source();source['pois'][0]['active']=None;result=self.project(source)
        self.assertIn('access_navigation_unknown',self.codes(result));self.assertIsNone(result['contract']['accesses'][0]['navigation_enabled'])

    def test_unconfirmed_relation_is_not_promoted(self):
        source=self.source();next(s for s in source['access_services'] if s['id']=='unit1-service')['review_status']='pending'
        result=self.project(source);self.assertIn('access_service_unreviewed',self.codes(result))
        self.assertFalse(any(s['locality_id']=='unit1' for s in result['contract']['services']))

    def test_editor_accepted_relation_list_is_authoritative(self):
        source=self.source();source['pois'][0]['access_service_ids'].remove('unit1-service')
        result=self.project(source);self.assertIn('access_service_not_accepted_by_snapshot',self.codes(result))

    def test_building_access_requires_the_parent_service(self):
        source=self.source();source['access_services']=[s for s in source['access_services'] if s['id']!='building-service']
        result=self.project(source);self.assertIn('building_access_link_invalid',self.codes(result))

    def test_own_external_access_does_not_invent_a_building_service(self):
        source=self.source();service=next(s for s in source['access_services'] if s['id']=='unit1-service');service['mode']='own_external_access';service.pop('via_building_id')
        result=self.project(source);self.assertEqual(result['status'],'ready',result['issues'])
        self.assertFalse(any(s['locality_id']=='building' for s in result['contract']['services']))

    def test_confirmed_associated_building_relation_is_used_without_inference(self):
        with fixture.connection(self.db) as conn:
            data=json.loads(conn.execute('SELECT data FROM entities WHERE id="unit1"').fetchone()[0]);data.pop('building_locality_id')
            conn.execute('UPDATE entities SET data=? WHERE id="unit1"',(json.dumps(data),))
            conn.execute('INSERT INTO entities VALUES(?,?,?,?,?)',('association','relation',1,0,json.dumps({'type':'associated_building','from':'unit1','to':'building','review_status':'confirmed'})))
        result=self.project();self.assertEqual(result['status'],'ready',result['issues'])
        self.assertEqual(next(l for l in result['contract']['localities'] if l['id']=='unit1')['building_id'],'building')
        self.assertTrue(any(row['source_id']=='association' for row in result['lineage']))

    def test_conflicting_parent_sources_are_not_resolved_by_arbitrary_order(self):
        source=self.source();source['locality_relations'].append({'id':'conflict','type':'associated_building','from':'unit1','to':'other','review_status':'confirmed'})
        result=self.project(source);self.assertIn('locality_parent_ambiguous',self.codes(result))
        self.assertNotIn('building_id',next(l for l in result['contract']['localities'] if l['id']=='unit1'))

    def test_group_parent_must_not_conflict_with_unit_parent(self):
        source=self.source();next(l for l in source['localities'] if l['id']=='unit1')['parent_locality_id']='other'
        self.assertIn('unit_group_parent_conflict',self.codes(self.project(source)))

    def test_invalid_ancestor_cycle_or_type_is_blocked(self):
        for change in ('cycle','missing','type'):
            source=self.source();unit=next(l for l in source['localities'] if l['id']=='unit1')
            if change=='cycle':unit['parent_locality_id']='unit1'
            elif change=='missing':unit['parent_locality_id']='missing'
            else:unit['locality_type']='unrecognized'
            self.assertEqual(self.project(source)['status'],'blocked')

    def test_unrelated_pending_localities_are_not_activated_or_blocking(self):
        source=self.source();source['localities'].append({'id':'unused','name':'Incompleto','review_status':'pending'})
        source['access_services'].append({'id':'unused-service','to':'unused','from':'missing','review_status':'pending'})
        result=self.project(source);self.assertEqual(result['status'],'ready')
        self.assertNotIn('unused',{l['id'] for l in result['contract']['localities']})

    def test_route_context_is_checked_against_exact_native_service(self):
        request={'origin_id':'target','destination_id':'access','origin_locality_id':'unit1','destination_locality_id':'other'}
        result=self.project(requests=[request]);self.assertIn('route_locality_context_not_preserved',self.codes(result))

    def test_missing_catalog_is_reported_if_request_has_locality_context(self):
        source={'pois':[]};result=project_localities(source,None,[{'origin_id':'a','destination_id':'b','origin_locality_id':'unit1'}])
        self.assertEqual(result['status'],'blocked');self.assertEqual(result['contract'],None)
        self.assertEqual(project_localities(source,None)['status'],'not_applicable')

    def test_projection_is_deterministic_nonmutating_and_has_native_lineage(self):
        source=self.source();before=copy.deepcopy(source);result=self.project(source)
        self.assertEqual(result,self.project(source));self.assertEqual(source,before)
        for row in result['lineage']:self.assertEqual(len(row['source_sha256']),64)

    def test_native_projection_is_attached_only_to_the_new_adaptation_method(self):
        from novo_empacotador.workspace import Workspace, set_toml
        from test_actions import fixture_toml
        from test_scripting import editorial_config
        source=self.source();w=Workspace(self.root/'workspace');mapped=w.import_map(source)
        text=set_toml(fixture_toml(editorial_config()),'','project_id',source['project_id'])
        text+='\n[selection]\nmode="explicit"\nlocality_ids=["unit1","other"]\n'
        config=w.import_configuration(text)
        job=w.start(mapped['key'],config['key'],[{'origin_id':'access','destination_id':'target','origin_locality_id':'unit1','destination_locality_id':'other'}])
        for _ in range(500):
            job=w.job(job['key'])
            if job['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual(job['status'],'completed',job)
        plan=w.prepare_actions(job['candidate_key']);story=w.prepare_narrative(plan['key'])
        old=w._adaptation_record(story['key'],'adaptation/1');w._write('adaptations',old['key'],old)
        new=w.prepare_adaptation(story['key'])
        self.assertEqual(new['adaptation']['locality_projection']['status'],'ready')
        self.assertIn('locality_navigation',new['adaptation']['manifest_fields'])
        self.assertNotIn('locality_navigation',old['adaptation']['manifest_fields'])
        self.assertTrue(new['adaptation']['export_blocked']);self.assertEqual(w.adaptation(old['key']),old)
        self.assertEqual(w.adaptation(new['key']),new)


class AdaptationProjectionVersionTests(unittest.TestCase):
    setUp=test_cuts.CutTests.setUp
    tearDown=test_cuts.CutTests.tearDown
    def test_saved_legacy_adaptation_stays_reproducible_alongside_new_method(self):
        plan=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(plan['key'])
        old=self.w._adaptation_record(story['key'],'adaptation/1');self.w._write('adaptations',old['key'],old)
        self.assertNotIn('locality_projection',old['adaptation']);self.assertEqual(self.w.adaptation(old['key']),old)
        new=self.w.prepare_adaptation(story['key']);self.assertEqual(new['adaptation']['method_version'],'adaptation/4')
        self.assertNotEqual(old['key'],new['key']);self.assertEqual(self.w.adaptation(old['key']),old)

    def test_invalid_method_is_rejected(self):
        plan=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(plan['key'])
        with self.assertRaises(ConfigurationError):self.w._adaptation_record(story['key'],'adaptation/999')
