import copy,json,tempfile,unittest
from pathlib import Path
import core,walking_missions as walking
from test_field_missions import fixture as tactile_fixture

def fixture(root):
    snapshot,geo=tactile_fixture()
    for s in snapshot['segments']:s['piso_tatil']=False
    for f in geo['features']:f['properties']['piso_tatil']=False
    snapshot['pois']=[{'id':'walking-point-'+str(i),'source_id':'walking-point-'+str(i),'name':'Ponto reconhecível sintético '+str(i),'coordinates':c,'source_node_id':None} for i,c in enumerate(list(snapshot['nodes'].values())[:3])]
    for p in snapshot['pois']:
        geo['features'].append({'type':'Feature','id':p['id'],'geometry':{'type':'Point','coordinates':p['coordinates']},'properties':{'display_name':p['name'],'poi_active':True,'_gragoata':{'id':p['id'],'rev':1,'kind':'feature','layer_id':'poi-simbolos'}}})
    raw=core.encoded(geo);sha=core.digest(raw);(root/'sources').mkdir(exist_ok=True);(root/'sources'/(sha+'.source')).write_bytes(raw)
    p=core.new_project('CAMINHADA SINTÉTICA — NÃO PUBLICAR');p['source']={'sha256':sha,'snapshot':snapshot,'importer_version':3,'filename':'synthetic.geojson','issues':[]}
    return p

class WalkingTests(unittest.TestCase):
    def test_four_plans_without_tactile_or_nodes_and_offline_zip(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=fixture(root);before=copy.deepcopy(p);ids=[]
            for submode in ['accessible_path','general_circulation']:
                for circuit in [False,True]:
                    req={'start':'walking-point-0','end':'walking-point-0' if circuit else 'walking-point-2','waypoints':['walking-point-1'],'submode':submode,'title':submode+(' circuito' if circuit else ' aberto'),'operator':{'id':'synthetic-agent','name':'Agente sintético'},'return_contact':{}}
                    m=walking.create(p,root,req)['mission'];ids.append(m['id'])
                    self.assertEqual(m['planned']['waypoints'][0]['id'],'walking-point-1');self.assertEqual(m['planned']['start']['id']==m['planned']['end']['id'],circuit)
                    self.assertEqual(m['submode'],submode);self.assertNotIn('segment_id',m)
            self.assertEqual(p,before);self.assertEqual(len(walking.list_missions(p,root)['missions']),4)
            result=walking.export(p,root,ids)
            self.assertEqual(walking.export(p,root,ids),result)
            from tatil.walking import validate_bundle
            bundle=validate_bundle((root/'mission-exports'/result['filename']).read_bytes())
            self.assertEqual(len(bundle['missions']),4);self.assertEqual(bundle['geojson']['type'],'FeatureCollection')
    def test_unknown_repeated_and_changed_points_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=fixture(root);req={'start':'walking-point-0','end':'walking-point-2','waypoints':['walking-point-1'],'submode':'accessible_path','title':'Teste'}
            with self.assertRaises(ValueError):walking.planned(p,{**req,'start':'missing'})
            with self.assertRaises(ValueError):walking.planned(p,{**req,'waypoints':['walking-point-1']*2})
            p['source']['snapshot']['pois'][0]['coordinates'][0]+=0.001
            with self.assertRaises(ValueError):walking.create(p,root,req)

if __name__=='__main__':unittest.main()
