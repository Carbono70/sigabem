"""Synthetic Editor-owned evidence and immutable package binding reviews."""
import copy,json,tempfile,time,threading,unittest,urllib.request
from pathlib import Path
from test_guidance_projection import shape
from test_actions import fixture_toml
from test_scripting import editorial_config
from novo_empacotador.config import digest,ConfigurationError
from novo_empacotador.workspace import Workspace,set_toml,Conflict
from novo_empacotador.guidance_review import assess
from novo_empacotador.server import make_server


def native_source():
    source=shape({3:{'piso_tatil':False,'vehicle_crossing':True}})
    rows={r['id']:r for r in source['editor_records']}
    def anchor(sid,fraction):
        row=rows[sid]
        return {'segment_id':sid,'segment_revision':row['rev'],'segment_sha256':digest({k:row[k] for k in ('id','rev','data')}),'geometry_sha256':digest(row['data']['geometry']),'direction':'forward','fraction':fraction}
    record={'id':'native-physical','rev':2,'kind':'source','data':{'type':'orientation_transition','contract_version':'sigabem.orientation-transition/1','schema_version':1,'name':'Passagem sintética','transition_kind':'mode_change','approval_scope':'physical_guidance','from_mode':'tactile_follow','to_mode':'metric_guidance','anchors':{'from':anchor('e2',1),'to':anchor('e3',0)},'review_status':'approved','connection_review_status':'confirmed','physical_passage_confirmed':True,'reviewed_by':'Revisor fictício','reviewed_at':'2026-11-21T10:00:00-03:00','distance':{'value_m':10,'source':'field','uncertainty_m':1,'review_status':'reviewed'},'reference_kind':'operational','reference_description':'Marco exclusivamente sintético.','surface':'Concreto fictício','vehicle_risk':'present','evidence':['vistoria-ficticia-1'],'pending_notes':[]}}
    source['editor_records'].append(record);return source


class GuidanceReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.w=Workspace(Path(self.temp.name)/'workspace');self.source=native_source()
        mapped=self.w.import_map(self.source);text=set_toml(fixture_toml(editorial_config()),'','project_id',self.source['project_id']);text=set_toml(text,'preparation','allow_metric_guidance',True)
        config=self.w.import_configuration(text);job=self.w.start(mapped['key'],config['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(500):
            job=self.w.job(job['key'])
            if job['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual(job['status'],'completed');plan=self.w.prepare_actions(job['candidate_key']);story=self.w.prepare_narrative(plan['key']);self.adaptation=self.w.prepare_adaptation(story['key'])
        self.event=self.adaptation['adaptation']['guidance_projection']['contract']['entries'][0]
        self.native=next(r for r in self.source['editor_records'] if r['id']=='native-physical')
    def tearDown(self):self.w.consumer_tests.close();self.temp.cleanup()
    def save(self,revision=0,native_id='native-physical'):
        return self.w.save_guidance_review(self.adaptation['key'],revision,[{'event_id':self.event['id'],'native_id':native_id}],'Responsável fictício','Conferência sintética do vínculo.')

    def test_options_preserve_editor_facts_and_validate_exact_native_hash_convention(self):
        before=copy.deepcopy(self.source);context=self.w.guidance_review_context(self.adaptation['key'])
        self.assertEqual(context['revision'],0);self.assertIsNone(context['latest'])
        candidate=context['options'][0]['candidates'][0];self.assertTrue(candidate['eligible']);self.assertEqual(candidate['record'],self.native['data'])
        self.assertEqual(self.source,before)

    def test_review_binds_only_native_evidence_and_stays_inert(self):
        record=self.save();body=record['review'];entry=body['proposed_contract']['entries'][0]
        self.assertEqual(entry['landmark'],self.native['data']['reference_description']);self.assertEqual(entry['distance']['meters'],10)
        self.assertTrue(entry['physical_passage_confirmed']);self.assertEqual(entry['review_status'],'draft');self.assertEqual(entry['fact_check_status'],'unverified')
        self.assertFalse(body['operational']);self.assertFalse(body['approval_granted']);self.assertEqual(self.w.guidance_review(record['key']),record)

    def test_clearing_binding_makes_new_revision_and_preserves_old(self):
        first=self.save();second=self.save(1,None)
        self.assertEqual(second['review']['previous_key'],first['key']);self.assertEqual(second['review']['bindings'],[])
        self.assertFalse(second['review']['proposed_contract']['entries'][0]['physical_passage_confirmed'])
        self.assertEqual(self.w.guidance_review(first['key']),first)

    def test_stale_write_does_not_replace_current_review(self):
        first=self.save()
        with self.assertRaises(Conflict):self.save()
        self.assertEqual(self.w.guidance_review_context(self.adaptation['key'])['latest'],first)

    def test_logic_approval_rejected_as_physical_and_no_missing_data_invented(self):
        for changes,code in (({'approval_scope':'topology_and_route_logic'},'native_physical_scope_required'),({'surface':None},'native_surface_missing'),({'evidence':[]},'native_evidence_missing'),({'physical_passage_confirmed':False},'native_physical_confirmation_required'),({'reviewed_at':'2026-11-21'},'native_reviewer_or_date_invalid'),({'vehicle_risk':'absent'},'native_vehicle_risk_conflicts')):
            native=copy.deepcopy(self.native);native['data'].update(changes)
            result=assess(self.source,self.adaptation['adaptation'],self.event,native)
            self.assertFalse(result['eligible']);self.assertIn(code,result['issues'])

    def test_invalid_distance_uncertainty_and_bool_are_rejected(self):
        for value in (None,-1,True):
            native=copy.deepcopy(self.native);native['data']['distance']['uncertainty_m']=value
            self.assertIn('native_distance_unreviewed_or_invalid',assess(self.source,self.adaptation['adaptation'],self.event,native)['issues'])
        native=copy.deepcopy(self.native);native['data']['distance']['uncertainty_m']=float('nan')
        with self.assertRaises(ValueError):assess(self.source,self.adaptation['adaptation'],self.event,native)

    def test_native_risk_cannot_override_explicit_absence_or_tactile_mode(self):
        for risk,mode in (('absent','metric_guidance'),('unknown','tactile_follow')):
            event=copy.deepcopy(self.event);event.update(vehicle_risk=risk,to_method=mode)
            self.assertIn('native_vehicle_risk_conflicts',assess(self.source,self.adaptation['adaptation'],event,self.native)['issues'])

    def test_reverse_interior_stale_and_different_predecessor_cannot_bind(self):
        for key,value in (('direction','reverse'),('fraction',.5),('segment_sha256','a'*64),('segment_revision',2),('segment_id','e1')):
            native=copy.deepcopy(self.native);native['data']['anchors']['from'][key]=value
            self.assertFalse(assess(self.source,self.adaptation['adaptation'],self.event,native)['eligible'])

    def test_unknown_event_native_actor_or_duplicate_change_rejected(self):
        for changes,actor in (([{'event_id':'foreign','native_id':None}],'x'),([{'event_id':self.event['id'],'native_id':'foreign'}],'x'),([{'event_id':self.event['id'],'native_id':None}]*2,'x'),([{'event_id':self.event['id'],'native_id':None}],'')):
            with self.assertRaises(ConfigurationError):self.w.save_guidance_review(self.adaptation['key'],0,changes,actor,'Motivo fictício')

    def test_same_native_does_not_bind_to_return_to_tactile(self):
        event=self.adaptation['adaptation']['guidance_projection']['contract']['entries'][-1]
        with self.assertRaises(ConfigurationError):self.w.save_guidance_review(self.adaptation['key'],0,[{'event_id':event['id'],'native_id':'native-physical'}],'x','Motivo')

    def test_history_tampering_is_rejected_even_with_rehashed_body(self):
        first=self.save();second=self.save(1,None)
        path=self.w._path('guidance_reviews',second['key']);changed=copy.deepcopy(second);changed['review']['previous_key']=None;changed['sha256']=digest(changed['review']);path.write_text(json.dumps(changed),encoding='utf-8')
        with self.assertRaises(ConfigurationError):self.w.guidance_review(second['key'])
        self.assertEqual(self.w.guidance_review(first['key']),first)

    def test_preparation_pins_specific_review_and_needs_new_version_for_changes(self):
        first=self.save();prepared=self.w.prepare_package(self.adaptation['key'],'synthetic-binding','1','guidance',guidance_review_key=first['key'])
        second=self.save(1,None)
        with self.assertRaises(Conflict):self.w.prepare_package(self.adaptation['key'],'synthetic-binding','1','guidance',guidance_review_key=second['key'])
        self.assertEqual(self.w.package_preparation(prepared['key']),prepared)
        self.assertEqual(prepared['preparation']['guidance_review_sha256'],first['sha256']);self.assertTrue(prepared['preparation']['export_blocked'])

    def test_historical_package_method_two_remains_reproducible(self):
        values={'package_id':'historical-binding','package_version':'1','purpose':'guidance'}
        body=self.w._package_body(self.adaptation['key'],values,'2026-11-21T12:00:00+00:00',method_version='package-preparation/2');key=digest(['historical-binding','1']);record={'key':key,'sha256':digest(body),'preparation':body}
        self.w._write('package_series',digest('historical-binding'),{'key':digest('historical-binding'),'package_id':'historical-binding','owner':body['owner']});self.w._write('package_preparations',key,record)
        self.save();self.assertEqual(self.w.package_preparation(key),record)

    def test_http_context_save_and_read_preserve_review(self):
        server=make_server(self.w);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
        try:
            with urllib.request.urlopen(base+'/api/guidance-review-context/'+self.adaptation['key']) as response:self.assertEqual(json.load(response)['revision'],0)
            data={'adaptation_key':self.adaptation['key'],'expected_revision':0,'changes':[{'event_id':self.event['id'],'native_id':'native-physical'}],'actor':'Teste','reason':'Teste sintético'}
            request=urllib.request.Request(base+'/api/save-guidance-review',data=json.dumps(data).encode(),headers={'Content-Type':'application/json','X-SigaBem-Local':'1'})
            with urllib.request.urlopen(request) as response:record=json.load(response)
            with urllib.request.urlopen(base+'/api/guidance-reviews/'+record['key']) as response:self.assertEqual(json.load(response),record)
        finally:server.shutdown();server.server_close();thread.join()

    def test_review_of_another_adaptation_cannot_be_attached(self):
        review=self.save();old=self.w._adaptation_record(self.adaptation['narrative_key'],'adaptation/2');self.w._write('adaptations',old['key'],old)
        with self.assertRaises(ConfigurationError):self.w.prepare_package(old['key'],'foreign-review','1','guidance',guidance_review_key=review['key'])

    def test_independent_writers_cannot_overwrite_same_revision(self):
        from concurrent.futures import ThreadPoolExecutor
        other=Workspace(self.w.root);barrier=threading.Barrier(2);original=self.w._write
        def hold(kind,key,record):
            if kind=='guidance_reviews':barrier.wait(timeout=10)
            return original(kind,key,record)
        self.w._write=hold;other._write=hold
        def save(workspace,actor):
            try:return workspace.save_guidance_review(self.adaptation['key'],0,[{'event_id':self.event['id'],'native_id':'native-physical'}],actor,'Conferência simultânea sintética')
            except Conflict:return None
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda pair:save(*pair),[(self.w,'A'),(other,'B')]))
            self.assertEqual(sum(r is not None for r in results),1)
            winner=next(r for r in results if r);self.assertEqual(self.w.guidance_review(winner['key']),winner)
        finally:self.w._write=original;other.consumer_tests.close()
