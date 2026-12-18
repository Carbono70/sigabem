import copy,io,json,tempfile,unittest,zipfile
from pathlib import Path
import core,field_missions as fm

def fixture():
    nodes={'n1':[-43.,-22.],'n2':[-42.9999,-22.],'n3':[-42.9998,-22.],'n4':[-42.9998,-21.9999]}
    segments=[{'id':'synthetic-s1','number':1,'nodeA':'n1','nodeB':'n2','piso_tatil':True,'geometry':{'type':'LineString','coordinates':[nodes['n1'],nodes['n2']]}},
              {'id':'synthetic-s2','number':2,'nodeA':'n3','nodeB':'n2','piso_tatil':True,'geometry':{'type':'LineString','coordinates':[nodes['n3'],nodes['n2']]}},
              {'id':'synthetic-s3','number':3,'nodeA':'n3','nodeB':'n4','piso_tatil':True,'geometry':{'type':'LineString','coordinates':[nodes['n3'],nodes['n4']]}}]
    snapshot={'project_id':'synthetic-project','revision':12,'nodes':nodes,'segments':segments}
    records=[{'id':k,'kind':'node','rev':1,'data':{'coordinate':v}} for k,v in nodes.items()]
    features=[{'type':'Feature','id':s['id'],'geometry':s['geometry'],'properties':{**{k:v for k,v in s.items() if k not in ['id','geometry']},'type':'route','_gragoata':{'id':s['id'],'rev':7+i,'layer_id':'rotas','kind':'feature'}}} for i,s in enumerate(segments)]
    geo={'type':'FeatureCollection','features':features,'gragoata':{'coordinate_system':'EPSG:4326','project':{'id':'synthetic-project','name':'SOMENTE TESTE SINTÉTICO','revision':12},'records':records}}
    return snapshot,geo

class FieldMissionTests(unittest.TestCase):
    def test_four_modes_v3_and_offline_guides(self):
        snapshot,geo=fixture()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'sources').mkdir();raw=core.encoded(geo);sha=core.digest(raw);(root/'sources'/(sha+'.source')).write_bytes(raw)
            p={'id':'b'*16,'name':'SOMENTE TESTE','source':{'sha256':sha,'snapshot':snapshot}};before=copy.deepcopy(p)
            walk=[{'segment_id':'synthetic-s1','direction':'A-B'},{'segment_id':'synthetic-s2','direction':'B-A'},{'segment_id':'synthetic-s3','direction':'A-B'}];missions=[]
            for mode in ['single','sequence']:
                for capture in ['full','express']:
                    m=fm.create(p,root,{'walk':walk if mode=='sequence' else walk[:1],'mode':mode,'capture_mode':capture,'title':mode+' '+capture,'operator':{'id':'synthetic-agent','name':'Teste'},'collection':{'sensors':{'gps_track':True}}})['mission'];missions.append(m)
                    self.assertEqual(m['module_version'],3);self.assertEqual(m['capture_mode'],capture);self.assertEqual(m['traversal_mode'],mode)
                    self.assertEqual([x['step_index'] for x in m['traversal']],list(range(len(m['segments']))))
                    self.assertTrue(m['collection']['sensors']['gps_track'])
                    if capture=='express':
                        self.assertEqual(m['profile']['required_media'],['video']);self.assertFalse(m['collection']['answers']['wetness'])
                        self.assertTrue(all(not v for k,v in m['collection']['media'].items() if k!='video'))
                    if mode=='sequence':self.assertEqual((m['traversal'][1]['start_node_id'],m['traversal'][1]['end_node_id']),('n2','n3'))
            result=fm.export(p,root,[m['id'] for m in missions]);self.assertEqual(result['module_version'],3)
            payload=(root/'mission-exports'/result['filename']).read_bytes();receiver=fm.domain_store(root/'receiver');receiver.import_bundle(payload,preview=True)
            self.assertEqual(receiver.summary()['missions'],[])
            with zipfile.ZipFile(io.BytesIO(payload)) as z:
                sent=json.loads(z.read('missions.json'))
                for m in sent:
                    self.assertEqual(len(m['locators']),len(m['segments']));self.assertEqual(m['locator'],m['locators'][0])
                    for i,loc in enumerate(m['locators']):
                        for kind in ['overview','detail']:
                            filename=f"guides/{m['id']}-step-{i:03d}-{kind}.png";self.assertEqual(loc[kind+'_file'],filename);self.assertTrue(z.read(filename).startswith(b'\x89PNG'))
            self.assertEqual(p,before);self.assertEqual(fm.export(p,root,[m['id'] for m in missions])['sha256'],result['sha256'])
    def test_legacy_v2_emitter_remains_unchanged(self):
        _,geo=fixture()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);store=fm.domain_store(root);base=store.import_map(core.encoded(geo))
            from tatil.mission_rules import CHECKS
            m=store.save_mission({'base_id':base['id'],'title':'LEGADO SINTÉTICO','operator':{'name':'Teste'},'segment_ids':['synthetic-s1'],'checks':[c['id'] for c in CHECKS],'return_contact':{'email':''}})
            self.assertEqual(m['module_version'],2);raw=store.export_bundle([m['id']]);receiver=fm.domain_store(root/'receiver');self.assertTrue(receiver.import_bundle(raw,preview=True))
            self.assertEqual(store.export_bundle([m['id']]),raw)
    def test_complete_individual_roundtrip_shared_importer(self):
        snapshot,geo=fixture()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'sources').mkdir();raw=core.encoded(geo);sha=core.digest(raw);(root/'sources'/(sha+'.source')).write_bytes(raw)
            p={'id':'a'*16,'name':'SOMENTE TESTE','source':{'sha256':sha,'snapshot':snapshot}};before=copy.deepcopy(p)
            created=fm.create(p,root,{'walk':[{'segment_id':'synthetic-s1','direction':'B-A'}],'mode':'single','capture_mode':'full','title':'MISSÃO SINTÉTICA','operator':{'name':'Agente de teste'},'instructions':'Não usar em campo.'})
            mission=created['mission'];self.assertEqual(mission['segments'][0]['rev'],7)
            self.assertEqual(mission['module_version'],3)
            exported=fm.export(p,root,[mission['id']]);data=(root/'mission-exports'/exported['filename']).read_bytes()
            receiver=fm.domain_store(root/'receiver');preview=receiver.import_bundle(data,preview=True)
            self.assertTrue(preview);self.assertEqual(fm.export(p,root,[mission['id']])['sha256'],exported['sha256']);self.assertEqual(p,before)
            self.assertEqual(fm.list_missions(p,root)['missions'][0]['status'],'issued')
    def test_oriented_sequence_requires_explicit_identity(self):
        snapshot,_=fixture();before=copy.deepcopy(snapshot)
        walk=[{'segment_id':'synthetic-s1','direction':'A-B'},{'segment_id':'synthetic-s2','direction':'B-A'}]
        steps=fm.validate_walk(snapshot,walk,'sequence');self.assertEqual(steps[0]['end_node_id'],steps[1]['start_node_id']);self.assertEqual(snapshot,before)
        walk[1]['direction']='A-B'
        with self.assertRaisesRegex(ValueError,'não conectados'):fm.validate_walk(snapshot,walk,'sequence')
        walk[1]['direction']='B-A';snapshot['nodes']['near']=snapshot['nodes']['n2'];snapshot['segments'][1]['nodeB']='near'
        with self.assertRaisesRegex(ValueError,'não conectados'):fm.validate_walk(snapshot,walk,'sequence')
        snapshot['segments'][1]['nodeB']=None
        with self.assertRaisesRegex(ValueError,'nós explícitos'):fm.validate_walk(snapshot,walk,'sequence')
    def test_duplicate_single_and_missing_revision(self):
        snapshot,geo=fixture();walk=[{'segment_id':'synthetic-s1','direction':'A-B'}]
        self.assertEqual(len(fm.validate_walk(snapshot,walk,'single')),1)
        with self.assertRaises(ValueError):fm.validate_walk(snapshot,walk*2,'sequence')
        with self.assertRaises(ValueError):fm.validate_walk(snapshot,walk,'sequence')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'sources').mkdir();raw=core.encoded(geo);sha=core.digest(raw);(root/'sources'/(sha+'.source')).write_bytes(raw)
            p={'source':{'sha256':sha,'snapshot':snapshot}};store=fm.domain_store(root)
            base=fm.prepare_base(p,root,store);self.assertEqual([s['rev'] for s in base['segments']],[7,8,9])
            self.assertEqual((root/'sources'/(sha+'.source')).read_bytes(),raw)
            geo['features'][0]['properties']['_gragoata'].pop('rev');raw2=core.encoded(geo);sha2=core.digest(raw2);(root/'sources'/(sha2+'.source')).write_bytes(raw2);p['source']['sha256']=sha2
            with self.assertRaisesRegex(ValueError,'revisão original'):fm.prepare_base(p,root,store)
    def test_portable_source_retains_revision_and_nodes(self):
        snapshot,geo=fixture();records=list(geo['gragoata']['records'])
        for f in geo['features']:
            props=copy.deepcopy(f['properties']);gm=props.pop('_gragoata');records.append({**gm,'data':{**props,'geometry':f['geometry']}})
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('manifest.json',core.encoded({'format':'gragoata-portable','project':geo['gragoata']['project']}));z.writestr('records.json',core.encoded(records))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'sources').mkdir();raw=buf.getvalue();sha=core.digest(raw);(root/'sources'/(sha+'.source')).write_bytes(raw)
            result=fm.source_geojson({'source':{'sha256':sha}},root)
            self.assertEqual(result['gragoata']['records'],geo['gragoata']['records']);self.assertEqual(result['features'][1]['properties']['_gragoata']['rev'],8)

if __name__=='__main__':unittest.main()
