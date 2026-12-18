import copy,io,json,tempfile,unittest,wave
from pathlib import Path
import core,project_model as pm,visual_workflow as wf
import test_locality_units as fixtures

def project():
    f=fixtures.UnitTests();f.setUp();f.curated();p=f.p;p['source']['sha256']='a'*64;p['source']['importer_version']=4
    p['source']['snapshot']['project_id']='synthetic';p['description']='Synthetic preparation workflow, no real field data.'
    for i,s in enumerate(p['source']['snapshot']['segments'],1):s['number']=i
    p['selected_locality_ids']=['sigabem:locality:ru'];p['alternatives_per_pair']=1
    return pm.create(p)
MODEL={'fingerprint':'f'*64,'voice_info':{'id':'ana','name':'Ana','locale':'pt-BR','engine':'supertonic-2','model_revision':'synthetic','model_sha256':'a'*64,'config_sha256':'b'*64,'license':'Synthetic','attribution':'Fixture','source_url':'https://example.org/fixture','use_restriction':'Synthetic test'}}
def through_descriptions(p):
    for s in ('map','selection'):wf.approve(p,s,'Synthetic reviewer')
    wf.refresh_connections(p);wf.approve(p,'connections','Synthetic reviewer')
    core.add_all_routes(p);wf.approve(p,'routes','Synthetic reviewer');wf.approve(p,'descriptions','Synthetic reviewer',facts_confirmed=True)
def through_scripts(p):
    through_descriptions(p);plan=wf.partition_preview(p)
    rows=[{'route_id':r['route_id'],'sections':copy.deepcopy(r['sections'])} for r in plan['routes']]
    wf.review_partition(p,plan['workflow_candidate_id'],rows,'Synthetic reviewer');wf.approve(p,'partition','Synthetic reviewer')
    wf.generate_scripts(p);wf.approve(p,'scripts','Synthetic reviewer',facts_confirmed=True,enable_interface_rehearsal=True)
def audio(p,root):
    stream=io.BytesIO()
    with wave.open(stream,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(44100);w.writeframes(b'\0\0'*4410)
    raw=stream.getvalue();(root/'audio').mkdir(exist_ok=True)
    for t in core.texts(p):
        spec=core.audio_spec(p,t['text'],MODEL);key=core.digest(core.encoded(spec));(root/'audio'/(key+'.wav')).write_bytes(raw)
        p['audio'][t['id']]={'key':key,'sha256':core.digest(raw),'duration_seconds':.1,'spec':spec,'reviewed':True}

class ProjectContainerTests(unittest.TestCase):
    def test_roundtrip_uses_one_shared_source_and_nested_visual_data(self):
        p=project();p['audio']={'old':{'reviewed':True}};raw=json.loads(core.encoded(p))
        self.assertNotIn('routes',raw);self.assertNotIn('audio',raw);self.assertNotIn('source',raw['preparation']['modules']['visual']['data'])
        restored=pm.materialize(raw);self.assertEqual(restored['audio'],p['audio']);self.assertEqual(restored['source'],p['source'])
        restored['routes']=[{'id':'changed'}];again=pm.materialize(json.loads(core.encoded(restored)));self.assertEqual(again['routes'],[{'id':'changed'}])
    def test_conversion_does_not_change_legacy_or_old_approvals(self):
        f=fixtures.UnitTests();f.setUp();f.curated();old=f.p;old['custom']={'approved':True};old['audio']={'x':{'reviewed':True}}
        before=copy.deepcopy(old);new=pm.create(old)
        self.assertEqual(old,before);self.assertEqual(new['audio'],old['audio']);self.assertEqual(new['custom'],old['custom'])
        self.assertEqual(new['visual_workflow']['approvals'],{})
    def test_future_modules_cannot_be_enabled(self):
        p=project();p['preparation']['modules']['mobility']['status']='enabled'
        with self.assertRaises(ValueError):core.encoded(p)

class VisualWorkflowTests(unittest.TestCase):
    def test_deselection_preserves_bound_scripts_without_dangling_bindings(self):
        import locality_selection as sel,navigation_texts as nt
        p=project();through_scripts(p);before=copy.deepcopy(p['navigation_texts']['bindings']);routes=copy.deepcopy(p['routes'])
        sel.apply(p,[]);nt.validate(p['navigation_texts'],p);self.assertEqual(core.texts(p),[])
        sel.apply(p,['sigabem:locality:ru']);self.assertEqual(p['routes'],routes);self.assertCountEqual(p['navigation_texts']['bindings'],before)
    def test_approvals_follow_order_and_never_invent_earlier_reviews(self):
        p=project()
        with self.assertRaises(ValueError):wf.approve(p,'scripts','Synthetic')
        self.assertEqual(wf.status(p)['next_step'],'map')
    def test_route_creation_defers_scripts_until_partition(self):
        p=project();through_descriptions(p)
        self.assertTrue(all(not r['sections'] and not r.get('editorial') for r in p['routes']))
        self.assertEqual(wf.status(p)['next_step'],'partition')
        with self.assertRaises(ValueError):wf.generate_scripts(p)
    def test_general_descriptions_survive_script_generation(self):
        p=project();through_scripts(p)
        self.assertEqual(wf.status(p)['next_step'],'audio')
        self.assertTrue(all(x['status']=='approved' for x in wf.status(p)['steps'][:7]))
        self.assertTrue(all(r['sections'] and r['section_roles'][0]['role']=='single' for r in p['routes']))
    def test_upstream_edit_marks_downstream_stale_without_deleting_approvals_or_audio(self):
        p=project();through_scripts(p);p['audio']={'preserved':{'reviewed':True}};previous=copy.deepcopy(p['visual_workflow']['approvals'])
        p['routes'][0]['overview']+=' Edited.';s=wf.status(p)
        self.assertEqual(s['steps'][4]['status'],'stale');self.assertEqual(s['steps'][5]['status'],'stale')
        self.assertEqual(p['visual_workflow']['approvals'],previous);self.assertTrue(p['audio']['preserved']['reviewed'])
    def test_same_connection_report_does_not_invalidate_approval_due_to_timestamp(self):
        p=project();through_descriptions(p);wf.refresh_connections(p)
        self.assertEqual(wf.status(p)['steps'][2]['status'],'approved')
    def test_area_texts_are_editorial_only_and_never_claim_sensor_operation(self):
        p=project()
        with self.assertRaises(ValueError):wf.area_content(p,[{'purpose':'localization','text':'GPS guaranteed','scope':'operational'}])
        wf.area_content(p,[{'purpose':'localization','text':'Synthetic draft','scope':'editorial_only'}])
        self.assertFalse(p.get('navigation_texts'))
    def test_partition_rejects_missing_reference_and_unexplained_exception(self):
        p=project();through_descriptions(p);plan=wf.partition_preview(p);rows=[{'route_id':r['route_id'],'sections':copy.deepcopy(r['sections'])} for r in plan['routes']]
        rows[0]['sections'][0]['end_reference']=''
        with self.assertRaises(ValueError):wf.review_partition(p,plan['workflow_candidate_id'],rows,'Synthetic')
    def test_complete_pipeline_exports_only_visual_with_provenance(self):
        p=project();through_scripts(p)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);audio(p,root);wf.approve(p,'audio','Synthetic',root=root,model=MODEL);wf.approve(p,'release','Synthetic',root=root,model=MODEL)
            self.assertIsNone(wf.status(p)['next_step']);m=core.make_manifest(p,MODEL)
            self.assertEqual(m['preparation']['module_id'],'visual');self.assertEqual(m['preparation']['source_sha256'],m['source_info']['sha256'])
            self.assertTrue(all(r['section_roles'][0]['role']=='single' for r in m['routes']))
            self.assertNotIn('mobility',m);self.assertNotIn('photos',m)
            p['voice']['dictionary']=[{'written':'UFF','spoken':'U F F','approved':True}]
            with self.assertRaises(ValueError):core.make_manifest(p,MODEL)
    def test_audio_approval_requires_listening_and_actual_integrity(self):
        p=project();through_scripts(p)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);audio(p,root);next(iter(p['audio'].values()))['reviewed']=False
            with self.assertRaises(ValueError):wf.approve(p,'audio','Synthetic',root=root,model=MODEL)

if __name__=='__main__':unittest.main()
