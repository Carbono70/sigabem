import copy,unittest,io,json,tempfile,wave,zipfile,subprocess
from pathlib import Path
import navigation_texts as nt,core
from test_interconnection import project

class NavigationTextsTests(unittest.TestCase):
    def test_access_arrival_field_is_imported_as_its_own_unverified_draft(self):
        entries=nt.from_map_records([{'id':'container','kind':'feature','rev':4,'data':{'geometry':{'type':'Point','coordinates':[0,0]},'arrival_description':'Chegada ao próprio acesso cadastrado.'}}],2425)['entries']
        self.assertEqual(len(entries),1);e=entries[0]
        self.assertEqual((e['target_type'],e['target_id'],e['purpose']),('access','container','arrival_guidance'))
        self.assertEqual(e['review_status'],'draft');self.assertEqual(e['fact_check_status'],'unverified');self.assertEqual(e['source_refs'][0]['target_revision'],4)
    def setUp(self):
        self.p=project();self.p['source']['snapshot']['project_id']='synthetic'
        for i,s in enumerate(self.p['source']['snapshot']['segments'],1):s['number']=i
        r=core.add_route(self.p,'a','c',['ab','bc'],'Ensaio');self.r=r
        self.e=nt.draft('example','template','trajectory-template','journey_overview','Exemplo de apresentação.')
        nt.import_entries(self.p,[self.e])
    def composed(self):return nt.compose(self.p,self.r['id'],'journey_overview',self.e['id'],'Trajeto com piso tátil cadastrado.')
    def test_import_and_composition_preserve_existing_approvals(self):
        routes=copy.deepcopy(self.p['routes']);old_audio=copy.deepcopy(self.p['audio'])
        e=self.composed();self.assertEqual(e['review_status'],'draft')
        self.assertEqual(self.p['routes'],routes);self.assertEqual(self.p['audio'],old_audio)
        self.assertEqual(e['source_refs'][0]['id'],'example')
    def test_batch_approval_is_atomic_and_keeps_fact_gate(self):
        e=self.composed();before=copy.deepcopy(self.p['navigation_texts'])
        with self.assertRaises(ValueError):nt.approve_many(self.p,[e['id']],'Synthetic reviewer')
        self.assertEqual(self.p['navigation_texts'],before)
        e['fact_check_status']='confirmed';nt.approve_many(self.p,[e['id']],'Synthetic reviewer')
        self.assertEqual(next(x for x in self.p['navigation_texts']['entries'] if x['id']==e['id'])['review_status'],'approved')
    def test_drafts_never_export_as_live_narration(self):
        self.composed()
        with self.assertRaises(ValueError):nt.export_extension(self.p)
    def test_approval_requires_facts_and_does_not_approve_listening(self):
        e=self.composed()
        with self.assertRaises(ValueError):nt.approve(self.p,e['id'],'Revisor')
        e['fact_check_status']='confirmed';nt.approve(self.p,e['id'],'Revisor')
        self.assertEqual(nt.export_extension(self.p)['entries'][0]['audio_id'],nt.audio_id(e))
        self.assertEqual(self.p['audio'],{})
    def test_only_changed_text_loses_its_audio_approval(self):
        e=self.composed();tid=nt.audio_id(e);self.p['audio']={tid:{'reviewed':True},'legacy':{'reviewed':True}}
        value=copy.deepcopy(self.p['navigation_texts']);value['entries'][-1]['text']='Texto modificado.'
        nt.update(self.p,value)
        self.assertFalse(self.p['audio'][tid]['reviewed']);self.assertTrue(self.p['audio']['legacy']['reviewed'])
        self.assertEqual(self.p['navigation_text_history'][0]['text'],e['text'])
    def test_metadata_change_does_not_regenerate_identical_recording(self):
        e=self.composed();tid=nt.audio_id(e);self.p['audio'][tid]={'reviewed':True}
        value=copy.deepcopy(self.p['navigation_texts']);value['entries'][-1]['review_notes'].append('Nota adicional.')
        self.assertEqual(nt.update(self.p,value),[]);self.assertTrue(self.p['audio'][tid]['reviewed'])
    def test_invalid_update_is_atomic(self):
        self.composed();before=copy.deepcopy(self.p);value=copy.deepcopy(self.p['navigation_texts']);value['entries'][-1]['text']='Modificado';value['bindings'][0]['route_id']='missing'
        with self.assertRaises(ValueError):nt.update(self.p,value)
        self.assertEqual(before,self.p)
    def test_no_silent_source_replacement(self):
        changed=copy.deepcopy(self.e);changed['revision']=2;changed['text']='Nova fonte';changed['text_hash']=nt.hash_text(changed['text'])
        nt.import_entries(self.p,[changed]);self.assertEqual(self.p['navigation_texts']['entries'][0]['text'],self.e['text'])
        self.assertEqual(len(self.p['navigation_text_source_updates']),1)
    def test_wrong_access_binding_rejected(self):
        e=nt.draft('wrong','access','elsewhere','entry_guidance','Entrada.');value=nt.empty();value['entries']=[e];value['bindings']=[{'route_id':self.r['id'],'purpose':'destination_entry','text_id':'wrong'}]
        with self.assertRaises(ValueError):nt.validate(value,self.p)
    def test_unresolved_placeholders_cannot_be_approved(self):
        e=self.composed();e['text']='Percorra N metros até o Bloco X.';e['text_hash']=nt.hash_text(e['text']);e['fact_check_status']='confirmed'
        with self.assertRaises(ValueError):nt.approve(self.p,e['id'],'Revisor')
    def test_source_revision_changes_require_review(self):
        e=self.composed();e['fact_check_status']='confirmed';self.p['source']['snapshot']['revision']+=1
        with self.assertRaisesRegex(ValueError,'outra revisão'):nt.approve(self.p,e['id'],'Revisor')
    def test_condition_unknown_or_changed_cannot_be_approved(self):
        e=self.composed();e['fact_check_status']='confirmed';e['conditions']=[{'entity_id':'door','entity_revision':1,'field':'open','expected':True}]
        with self.assertRaises(ValueError):nt.approve(self.p,e['id'],'Revisor')
        self.p['source']['snapshot']['locality_context']={'records':[{'id':'door','rev':1,'data':{'open':False}}]}
        with self.assertRaises(ValueError):nt.approve(self.p,e['id'],'Revisor')
        self.p['source']['snapshot']['locality_context']['records'][0]['data']['open']=True
        nt.approve(self.p,e['id'],'Revisor')
    def test_manifest_audio_alias_and_real_zip_importer(self):
        model={'fingerprint':'f'*64,'voice_info':{'id':'ana','name':'Ana','locale':'pt-BR','engine':'supertonic-2','model_revision':'synthetic','model_sha256':'a'*64,'config_sha256':'b'*64,'license':'Synthetic','attribution':'Fixture','source_url':'https://example.org/fixture','use_restriction':'Synthetic test'}}
        e=self.composed();e['text']=self.r['overview'];e['text_hash']=nt.hash_text(e['text']);e['fact_check_status']='confirmed';nt.approve(self.p,e['id'],'Ensaio')
        stream=io.BytesIO()
        with wave.open(stream,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(44100);w.writeframes(b'\0\0'*4410)
        raw=stream.getvalue();record={'key':'a'*64,'sha256':core.digest(raw),'duration_seconds':.1,'spec':core.audio_spec(self.p,e['text'],model),'reviewed':True}
        self.p['audio'][self.r['id']+'-overview']=copy.deepcopy(record);self.p['audio'][nt.audio_id(e)]=copy.deepcopy(record)
        m=core.make_manifest(self.p,model)
        self.assertEqual(len(m['audio']),1);self.assertEqual(m['navigation_texts']['entries'][0]['audio_id'],m['audio'][0]['id'])
        with tempfile.TemporaryDirectory() as tmp:
            bundle=Path(tmp)/'synthetic.zip'
            with zipfile.ZipFile(bundle,'w') as z:z.writestr('manifest.json',core.encoded(m));z.writestr(m['audio'][0]['path'],raw)
            node=core.BASE.parents[3]/'runtime/node/node.exe'
            result=subprocess.run([str(node),str(core.BASE/'validate-app.cjs'),str(bundle)],capture_output=True,text=True,encoding='utf-8',timeout=60)
            self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(json.loads(result.stdout)['verified_audio'],1)

if __name__=='__main__':unittest.main()
