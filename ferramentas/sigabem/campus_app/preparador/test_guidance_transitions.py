import copy,json,unittest
import core,guidance_transitions as gt
import test_navigation_texts as fixtures

class GuidanceTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.NavigationTextsTests();f.setUp();self.p=f.p;self.r=f.r
        self.p['source']['sha256']='a'*64;self.p['source']['snapshot']['revision']=42
        self.s=self.p['source']['snapshot']['segments'];self.s[0]['piso_tatil']=True;self.s[1].update(piso_tatil=False,acessivel=False,piso='Pedra')
        self.p['source']['snapshot']['segment_revisions']={s['id']:1 for s in self.s}
    def entry(self):
        sid=self.s[1]['id'];iid=self.r['id']+'-'+sid;self.r['ready']=True;self.r['instructions'][sid]['reviewed']=True
        return {'id':'event','event_type':'leave_tactile','route_id':self.r['id'],'section_id':self.r['sections'][0]['id'],
          'instruction_id':iid,'at_instruction_id':iid,'anchor':{'segment_id':sid,'fraction':0,'direction':'forward','segment_revision':1,'segment_sha256':gt.sha(self.s[1])},
          'source_revision':42,'source_sha256':'a'*64,'from_method':'tactile_follow','to_method':'metric_guidance',
          'distance':{'meters':10,'method':'field_measurement','source':'Synthetic measurement','uncertainty_m':1},
          'reference_kind':'physical_landmark','landmark':'Synthetic landmark','surface':'Pedra','vehicle_risk':'absent','evidence_refs':['synthetic'],
          'review_status':'reviewed','fact_check_status':'verified','reviewed_by':'Synthetic reviewer','reviewed_at':'2026-11-14T15:00:00Z',
          'manual_confirmation_required':True,'connection_review_status':'confirmed','physical_passage_confirmed':True}
    def native(self):
        snap=self.p['source']['snapshot'];snap['segment_native_sha256']={s['id']:gt.sha(['synthetic',s['id']]) for s in self.s}
        anchor=lambda s,f:{'segment_id':s['id'],'segment_revision':1,'geometry_sha256':gt.sha(s['geometry']),'segment_sha256':snap['segment_native_sha256'][s['id']],'fraction':f,'direction':'forward'}
        d={'type':'orientation_transition','schema_version':1,'contract_version':'sigabem.orientation-transition/1','name':'Synthetic native transition','anchors':{'from':anchor(self.s[0],1),'to':anchor(self.s[1],0)},
           'from_mode':'tactile_follow','to_mode':'metric_guidance','review_status':'approved','physical_passage_confirmed':True,'connection_review_status':'confirmed',
           'distance':{'value_m':10,'source':'field','uncertainty_m':1,'review_status':'reviewed'},'reference_kind':'physical_landmark','reference_description':'Synthetic landmark',
           'evidence':['synthetic'],'surface':'Pedra','reviewed_by':'Synthetic','reviewed_at':'2026-11-14T15:00:00Z','vehicle_risk':'absent','pending_notes':[]}
        snap['locality_context']={'records':[{'id':'native','kind':'source','data':d}]}
        return d
    def test_preview_preserves_source_routes_audio_and_physical_flags(self):
        original=copy.deepcopy(self.p);r=gt.preview(self.p)
        self.assertEqual(original,self.p);self.assertFalse(r['creates_graph_connections'])
        self.assertTrue(any(e['event_type']=='leave_tactile' for e in r['routes'][0]['events']))
        self.assertTrue(all(not e['operational'] for e in r['routes'][0]['events']))
        self.assertFalse(self.s[1]['acessivel'])
    def test_unknown_is_not_tactile_or_metric_by_assumption(self):
        self.s[1]['piso_tatil']=None
        self.assertIsNone(gt.preview(self.p)['routes'][0]['spans'][1]['method'])
    def test_vehicle_warning_is_before_zone_and_manual(self):
        self.s[1]['rua']=True;e=gt.preview(self.p)['routes'][0]['events'][-1]
        self.assertEqual(e['event_type'],'before_vehicle_zone');self.assertEqual(e['anchor']['fraction'],0)
        self.assertTrue(e['manual_confirmation_required'])
    def test_save_requires_exact_current_preview(self):
        report=gt.preview(self.p);gt.save_drafts(self.p,report);report['source_revision']=41
        with self.assertRaises(ValueError):gt.save_drafts(self.p,report)
    def test_defaults_retain_metric_fallback_but_cannot_disable_guards(self):
        self.assertTrue(gt.settings(self.p)['allow_metric_guidance'])
        with self.assertRaises(ValueError):gt.settings(self.p,{'manual_confirmation_required':False})
    def test_export_requires_review_and_current_source(self):
        e=self.entry();self.p['guidance_events']=[e];self.assertEqual(len(gt.export_extension(self.p)['entries']),1)
        e['source_revision']=41
        with self.assertRaises(ValueError):gt.export_extension(self.p)
    def test_geometry_or_attribute_change_invalidates(self):
        self.p['guidance_events']=[self.entry()];self.s[1]['piso']='changed'
        with self.assertRaises(ValueError):gt.export_extension(self.p)
    def test_direction_must_match_route(self):
        e=self.entry();e['anchor']['direction']='reverse';self.p['guidance_events']=[e]
        with self.assertRaises(ValueError):gt.export_extension(self.p)
    def test_interior_event_cannot_announce_turn_at_instruction_start(self):
        e=self.entry();e['anchor']['fraction']=.422;self.p['guidance_events']=[e]
        with self.assertRaisesRegex(ValueError,'divisão rastreável'):gt.export_extension(self.p)
    def test_metric_preference_controls_real_candidates_and_interconnection(self):
        import interconnection
        self.p['selected_poi_ids']=['a','c']
        self.assertTrue(core.candidates(self.p,'a','c'))
        self.p['guidance_configuration']={'allow_metric_guidance':False}
        self.assertEqual(core.candidates(self.p,'a','c'),[])
        self.assertFalse(interconnection.check(self.p)['all_pairs_have_route'])
    def test_unreviewed_distance_landmark_or_connection_blocks(self):
        for key,value in [('landmark',''),('physical_passage_confirmed',False),('connection_review_status','pending'),('vehicle_risk','unknown'),('review_status','draft')]:
            e=self.entry();e[key]=value;self.p['guidance_events']=[e]
            with self.subTest(key=key),self.assertRaises(ValueError):gt.export_extension(self.p)
        e=self.entry();e['distance']['uncertainty_m']=None;self.p['guidance_events']=[e]
        with self.assertRaises(ValueError):gt.export_extension(self.p)
    def test_provenance_binds_actual_record_not_just_root_hash(self):
        self.p['guidance_events']=[self.entry()];ext=gt.export_extension(self.p);prov=gt.provenance(self.p,ext);sid=self.s[1]['id']
        self.assertEqual(json.loads(prov[sid]['canonical_json']),self.s[1]);self.assertEqual(prov[sid]['sha256'],self.p['guidance_events'][0]['anchor']['segment_sha256'])
    def test_turn_changes_with_orientation_without_connecting_gap(self):
        s={'segments':[{'id':'east','geometry':{'type':'LineString','coordinates':[[-43.13,-22.9],[-43.129,-22.9]]}},
                       {'id':'south','geometry':{'type':'LineString','coordinates':[[-43.129,-22.9],[-43.129,-22.901]]}}]}
        a={'segment_id':'east','fraction':1,'direction':'forward'};b={'segment_id':'south','fraction':0,'direction':'forward'}
        out=gt.turn(s,a,b);self.assertEqual(out['side'],'right');self.assertFalse(out['physical_connection_inferred'])
        b['direction']='reverse';a['direction']='reverse';self.assertEqual(gt.turn(s,b,a)['side'],'left')
    def test_native_approval_never_suffices_without_dependencies(self):
        self.p['source']['snapshot']['locality_context']={'records':[{'id':'native','kind':'source','data':{'type':'orientation_transition','review_status':'approved','anchors':{}}}]}
        self.assertFalse(gt.native_preview(self.p)[0]['eligible_for_binding'])
    def test_new_source_cannot_export_metric_walk_without_reviewed_transition(self):
        self.r['ready']=True;self.p['source']['snapshot']['guidance_context']={'contract_version':gt.CONTRACT}
        self.assertTrue(any(i['issue']=='reviewed_transition_binding_missing' for i in gt.route_requirements(self.p)))
        self.p['guidance_events']=[self.entry()];self.assertEqual(gt.route_requirements(self.p),[])
    def test_native_bind_and_withdraw_preserve_review_history(self):
        self.native();e=self.entry();gt.bind_native(self.p,'native',e)
        self.assertEqual(self.p['guidance_events'][0]['native_transition_id'],'native')
        self.assertTrue(gt.export_extension(self.p))
        gt.unbind(self.p,'event');self.assertEqual(self.p['guidance_events'],[])
        self.assertEqual(self.p['guidance_event_history'][0]['id'],'event')
    def test_instruction_change_requires_new_association_review(self):
        self.native();gt.bind_native(self.p,'native',self.entry())
        self.r['instructions'][self.s[1]['id']]['text']='Changed synthetic instruction'
        with self.assertRaisesRegex(ValueError,'Texto da instrução mudou'):gt.export_extension(self.p)
    def test_cannot_associate_unrelated_anchor_to_a_reviewed_native_record(self):
        self.native();e=self.entry();e['anchor']['fraction']=.5
        with self.assertRaisesRegex(ValueError,'âncoras revisadas'):gt.bind_native(self.p,'native',e)
    def test_native_reviewed_risk_cannot_be_overridden_during_binding(self):
        self.native();e=self.entry();e['vehicle_risk']='present'
        with self.assertRaisesRegex(ValueError,'Risco diverge'):gt.bind_native(self.p,'native',e)
    def test_same_mode_topological_join_does_not_create_a_spoken_transition(self):
        self.s[0]['piso_tatil']=False;d=self.native();d['from_mode']='metric_guidance'
        result=gt.binding_proposals(self.p,'native',self.r['id'])
        self.assertEqual(result['candidates'],[]);self.assertIn('não cria aviso ou checkpoint',result['reason_if_empty'])
    def test_silent_join_still_requires_independent_physical_review(self):
        self.s[0]['piso_tatil']=False;d=self.native();d['from_mode']='metric_guidance';d['review_status']='draft'
        self.r['ready']=True;self.p['source']['snapshot']['guidance_context']={'contract_version':gt.CONTRACT}
        self.assertTrue(any(i['issue']=='physical_connection_review_pending' for i in gt.route_requirements(self.p)))
        self.assertFalse(self.p.get('guidance_events'))
    def test_topology_approval_is_current_but_never_operational_even_with_full_fields(self):
        d=self.native();d['approval_scope']='topology_and_route_logic'
        row=gt.native_preview(self.p)[0]
        self.assertTrue(row['logic_approved_current']);self.assertFalse(row['eligible_for_binding'])
        self.assertIn('editorial_approval_only',row['issues'])
        with self.assertRaises(ValueError):gt.bind_native(self.p,'native',self.entry())
    def test_topology_approval_becomes_stale_after_source_attribute_changes(self):
        d=self.native();d['approval_scope']='topology_and_route_logic';self.s[0]['piso']='Changed'
        self.p['source']['snapshot']['segment_native_sha256'][self.s[0]['id']]=gt.sha(['changed'])
        row=gt.native_preview(self.p)[0];self.assertFalse(row['logic_approved_current']);self.assertEqual(row['effective_status'],'stale')
    def test_event_editorial_scope_does_not_bypass_operational_gate(self):
        e=self.entry();e['approval_scope']='topology_and_route_logic';self.p['guidance_events']=[e]
        with self.assertRaises(ValueError):gt.export_extension(self.p)
    def test_physical_scope_still_requires_independent_physical_fields(self):
        d=self.native();d['approval_scope']='physical_guidance';d['physical_passage_confirmed']=False
        self.assertFalse(gt.native_preview(self.p)[0]['eligible_for_binding'])
        d['physical_passage_confirmed']=True;gt.bind_native(self.p,'native',self.entry())
        self.assertEqual(gt.export_extension(self.p)['entries'][0]['approval_scope'],'physical_guidance')
    def test_unknown_or_explicit_null_scope_is_not_a_permission(self):
        for scope in (None,'unknown',4):
            e=self.entry();e['approval_scope']=scope;self.p['guidance_events']=[e]
            with self.subTest(scope=scope),self.assertRaises(ValueError):gt.export_extension(self.p)

if __name__=='__main__':unittest.main()
