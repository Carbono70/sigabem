"""Editorial sign-off on exact synthetic content, independent of physical gates."""
import copy,json,threading,unittest,urllib.request
import test_guidance_review as fixture
from novo_empacotador.editorial_review import inventory,normalize,project,summary
from novo_empacotador.config import digest,ConfigurationError
from novo_empacotador.workspace import Workspace,Conflict
from novo_empacotador.package_readiness import report
from novo_empacotador.server import make_server


class EditorialReviewTests(unittest.TestCase):
    setUp=fixture.GuidanceReviewTests.setUp
    tearDown=fixture.GuidanceReviewTests.tearDown
    def change(self,item=None,status='approved'):
        item=item or next(i for i in inventory(self.adaptation['adaptation']) if i['kind']=='instruction' and i['text'])
        return {'item_id':item['id'],'status':status,'note':'Linguagem e contexto conferidos na fonte sintética.','evidence':['conferencia-editorial-ficticia'],'checks':{'language':True,'sequence':True,'factual_context':True}}
    def save(self,revision=0,change=None):return self.w.save_editorial_review(self.adaptation['key'],revision,[change or self.change()],'Revisor fictício','Conferência editorial sintética')

    def test_context_is_read_only_and_paginates_items_without_loss(self):
        context=self.w.editorial_review_context(self.adaptation['key'],0,2)
        self.assertEqual(context['revision'],0);self.assertIsNone(context['latest']);self.assertEqual(len(context['items']),2)
        ids=[]
        for offset in range(0,context['total'],2):ids.extend(i['id'] for i in self.w.editorial_review_context(self.adaptation['key'],offset,2)['items'])
        self.assertEqual(ids,[i['id'] for i in inventory(self.adaptation['adaptation'])]);self.assertEqual(len(ids),len(set(ids)))

    def test_approval_preserves_content_and_is_not_package_or_field_approval(self):
        before=copy.deepcopy(self.adaptation);saved=self.save();projection=project(self.adaptation,saved)
        self.assertEqual(self.w.editorial_review(saved['key']),saved);self.assertFalse(saved['review']['approval_granted']);self.assertFalse(saved['review']['summary']['physical_approval_granted'])
        self.assertEqual([i['text'] for i in projection['instructions']],[i['text'] for i in before['adaptation']['manifest_fields']['instructions']]);self.assertEqual(self.adaptation,before)

    def test_phase_approval_completes_metadata_without_activating_association(self):
        item=next(i for i in inventory(self.adaptation['adaptation']) if i['kind']=='navigation_text' and i['text'])
        saved=self.save(change=self.change(item));fields=project(self.adaptation,saved);entry=next(t for t in fields['navigation_texts']['entries'] if t['id']==item['id'])
        self.assertEqual(entry['review_status'],'approved');self.assertEqual(entry['fact_check_status'],'unverified');self.assertEqual(entry['text'],item['text']);self.assertEqual(entry['reviewed_by'],'Revisor fictício')
        self.assertEqual(fields['navigation_texts']['bindings'],[]);self.assertEqual(entry['evidence_refs'],['conferencia-editorial-ficticia'])

    def test_missing_text_and_markers_cannot_be_approved(self):
        item=copy.deepcopy(inventory(self.adaptation['adaptation'])[0])
        for value in (None,'','Bloco X','Siga N metros.'):
            item['text']=value
            with self.assertRaises(ConfigurationError):normalize({item['id']:item},self.change(item))

    def test_each_check_and_evidence_are_mandatory_for_approval(self):
        for field in ('language','sequence','factual_context'):
            change=self.change();change['checks'][field]=False
            with self.assertRaises(ConfigurationError):self.save(change=change)
        change=self.change();change['evidence']=[]
        with self.assertRaises(ConfigurationError):self.save(change=change)

    def test_invalid_item_status_extra_field_or_duplicate_changes_rejected(self):
        for change in ({**self.change(),'item_id':'foreign'},{**self.change(),'status':'accepted_exception'},{**self.change(),'new_text':'texto alterado'}):
            with self.assertRaises(ConfigurationError):self.save(change=change)
        with self.assertRaises(ConfigurationError):self.w.save_editorial_review(self.adaptation['key'],0,[self.change(),self.change()],'x','motivo')

    def test_needs_change_then_pending_retains_history(self):
        first=self.save();second=self.save(1,self.change(status='needs_change'));third=self.save(2,self.change(status='pending'))
        self.assertEqual(second['review']['parent_sha256'],first['sha256']);self.assertEqual(third['review']['decisions'][0]['status'],'pending')
        self.assertEqual(self.w.editorial_review(first['key']),first);self.assertEqual(self.w.editorial_review(second['key']),second)

    def test_stale_save_cannot_replace_current_revision(self):
        first=self.save()
        with self.assertRaises(Conflict):self.save()
        self.assertEqual(self.w.editorial_review_context(self.adaptation['key'])['latest'],first)

    def test_rehashed_history_tampering_is_rejected(self):
        first=self.save();second=self.save(1,self.change(status='needs_change'));changed=copy.deepcopy(second);changed['review']['parent_sha256']=None;changed['sha256']=digest(changed['review'])
        self.w._path('editorial_reviews',second['key']).write_text(json.dumps(changed),encoding='utf-8')
        with self.assertRaises(ConfigurationError):self.w.editorial_review(second['key'])
        self.assertEqual(self.w.editorial_review(first['key']),first)

    def test_preparation_pins_review_and_changes_need_new_version(self):
        first=self.save();prepared=self.w.prepare_package(self.adaptation['key'],'editorial-synthetic','1','guidance',editorial_review_key=first['key']);second=self.save(1,self.change(status='needs_change'))
        with self.assertRaises(Conflict):self.w.prepare_package(self.adaptation['key'],'editorial-synthetic','1','guidance',editorial_review_key=second['key'])
        self.assertEqual(self.w.package_preparation(prepared['key']),prepared);self.assertTrue(prepared['preparation']['export_blocked'])

    def test_foreign_adaptation_review_cannot_be_attached(self):
        saved=self.save();old=self.w._adaptation_record(self.adaptation['narrative_key'],'adaptation/3');self.w._write('adaptations',old['key'],old)
        with self.assertRaises(ConfigurationError):self.w.prepare_package(old['key'],'foreign-editorial','1','guidance',editorial_review_key=saved['key'])

    def test_historical_package_method_three_remains_reproducible(self):
        values={'package_id':'historical-editorial','package_version':'1','purpose':'guidance'}
        body=self.w._package_body(self.adaptation['key'],values,'2026-11-21T12:00:00+00:00',method_version='package-preparation/3');key=digest(['historical-editorial','1']);record={'key':key,'sha256':digest(body),'preparation':body}
        self.w._write('package_series',digest('historical-editorial'),{'key':digest('historical-editorial'),'package_id':'historical-editorial','owner':body['owner']});self.w._write('package_preparations',key,record)
        self.save();self.assertEqual(self.w.package_preparation(key),record)

    def test_readiness_reports_real_missing_gates_without_claiming_completion(self):
        review=self.save();prepared=self.w.prepare_package(self.adaptation['key'],'readiness-synthetic','1','guidance',editorial_review_key=review['key']);result=report(prepared)
        self.assertEqual(result['preparation_sha256'],prepared['sha256']);self.assertFalse(result['implementation_complete']);self.assertFalse(result['package_ready'])
        states={s['id']:s['status'] for s in result['stages']};self.assertEqual(states['identity'],'complete');self.assertEqual(states['archive'],'blocked');self.assertEqual(states['publication'],'blocked');self.assertEqual(states['editorial'],'pending')

    def test_complete_editorial_subset_does_not_grant_physical_or_package_approval(self):
        item=next(i for i in inventory(self.adaptation['adaptation']) if i['text']);result=summary([item],{item['id']:{'status':'approved'}})
        self.assertTrue(result['editorial_complete']);self.assertFalse(result['physical_approval_granted']);self.assertFalse(result['package_approval_granted'])

    def test_completed_editorial_gate_cannot_complete_missing_operational_gates(self):
        review=self.save();prepared=self.w.prepare_package(self.adaptation['key'],'readiness-separated','1','guidance',editorial_review_key=review['key'])
        synthetic=copy.deepcopy(prepared);synthetic['preparation']['editorial_summary']['editorial_complete']=True
        result=report(synthetic);self.assertEqual(next(s['status'] for s in result['stages'] if s['id']=='editorial'),'complete');self.assertFalse(result['implementation_complete']);self.assertFalse(result['approval_granted'])

    def test_independent_writers_cannot_overwrite_editorial_revision(self):
        from concurrent.futures import ThreadPoolExecutor
        other=Workspace(self.w.root);barrier=threading.Barrier(2);original=self.w._write
        def hold(kind,key,record):
            if kind=='editorial_reviews':barrier.wait(timeout=10)
            return original(kind,key,record)
        self.w._write=hold;other._write=hold
        def save(workspace,actor):
            try:return workspace.save_editorial_review(self.adaptation['key'],0,[self.change()],actor,'Conferência simultânea')
            except Conflict:return None
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda pair:save(*pair),[(self.w,'A'),(other,'B')]))
            self.assertEqual(sum(r is not None for r in results),1)
        finally:self.w._write=original;other.consumer_tests.close()

    def test_http_context_save_read_and_readiness(self):
        server=make_server(self.w);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
        try:
            with urllib.request.urlopen(base+'/api/editorial-review-context/'+self.adaptation['key']+'?offset=1&limit=2') as response:self.assertEqual(len(json.load(response)['items']),2)
            data={'adaptation_key':self.adaptation['key'],'expected_revision':0,'changes':[self.change()],'actor':'Revisor fictício','reason':'Conferência sintética'}
            request=urllib.request.Request(base+'/api/save-editorial-review',data=json.dumps(data).encode(),headers={'Content-Type':'application/json','X-SigaBem-Local':'1'})
            with urllib.request.urlopen(request) as response:review=json.load(response)
            with urllib.request.urlopen(base+'/api/editorial-reviews/'+review['key']) as response:self.assertEqual(json.load(response),review)
            prepared=self.w.prepare_package(self.adaptation['key'],'http-editorial','1','guidance',editorial_review_key=review['key'])
            with urllib.request.urlopen(base+'/api/package-readiness/'+prepared['key']) as response:self.assertFalse(json.load(response)['package_ready'])
        finally:server.shutdown();server.server_close();thread.join()
