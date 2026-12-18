import copy,json,subprocess,tempfile,unittest,zipfile
from pathlib import Path
import core,review_resources
class ReviewResourceTests(unittest.TestCase):
 def setUp(self):
  self.p=json.loads((core.BASE/'workspace/projects/676dacd8b3174d45.json').read_text(encoding='utf-8'))
  self.r=next(r for r in self.p['routes'] if r['origin']=='A' and r['destination']=='B')
  self.p['review_options']={'enabled':True,'route_ids':[self.r['id']],'columns':8,'rows':8}
 def test_direction_grid_and_context(self):
  before=copy.deepcopy(self.p);s,_=review_resources.scheme(self.p,self.r)
  self.assertEqual(before,self.p);self.assertTrue(s['context_segments'])
  for seg in s['segments']+s['context_segments']:
   self.assertTrue(all(0<=v<=1 for xy in seg['normalized_geometry'] for v in xy))
  reverse=next(r for r in self.p['routes'] if r['segment_ids']==self.r['segment_ids'][::-1])
  back,_=review_resources.scheme(self.p,reverse)
  self.assertEqual(s['segments'][0]['start_node_id'],back['segments'][-1]['end_node_id'])
  self.assertNotEqual(s['scheme_id'],back['scheme_id'])
  self.p['review_options']['columns']=9
  changed,_=review_resources.scheme(self.p,self.r);self.assertNotEqual(s['scheme_version'],changed['scheme_version'])
 def test_buildings_preserve_holes_and_extent(self):
  base,_=review_resources.scheme(self.p,self.r);self.assertGreater(len(base['buildings']),0)
  x0,y0=base['segments'][0]['oriented_geometry']['coordinates'][0];dx=.00001;dy=.00001
  outer=[[x0,y0],[x0+dx,y0],[x0+dx,y0+dy],[x0,y0+dy],[x0,y0]]
  hole=[[x0+dx/4,y0+dy/4],[x0+dx/2,y0+dy/4],[x0+dx/2,y0+dy/2],[x0+dx/4,y0+dy/2],[x0+dx/4,y0+dy/4]]
  self.p['source']['snapshot']['buildings']=[{'id':'fixture-building','geometry':{'type':'MultiPolygon','coordinates':[[outer,hole]]}}]
  result,_=review_resources.scheme(self.p,self.r)
  self.assertEqual(len(result['buildings'][0]['normalized_polygons'][0]),2)
  for polygon in result['buildings'][0]['normalized_polygons']:
   for ring in polygon:self.assertTrue(all(0<=v<=1 for pt in ring for v in pt))
  self.p['source']['snapshot']['buildings'][0]['geometry']['coordinates'][0][0][-1]=[0,0]
  with self.assertRaisesRegex(ValueError,'não fechado'):review_resources.scheme(self.p,self.r)
 def test_building_identity_and_limits(self):
  ring=[[0,0],[1,0],[1,1],[0,0]]
  b={'id':'building','name':None,'geometry':{'type':'Polygon','coordinates':[ring]}}
  self.p['source']['snapshot']['buildings']=[b,copy.deepcopy(b)]
  with self.assertRaisesRegex(ValueError,'duplicado'):review_resources.building_context(self.p,[0,0,1,1])
  self.p['source']['snapshot']['buildings']=[b]*2001
  with self.assertRaisesRegex(ValueError,'2000'):review_resources.building_context(self.p,[0,0,1,1])
 def test_unknown_is_not_false(self):
  next(s for s in self.p['source']['snapshot']['segments'] if s['id']==self.r['segment_ids'][0]).pop('tatil_alerta',None)
  result,warnings=review_resources.scheme(self.p,self.r)
  self.assertNotIn('alert_surface',result['segments'][0])
  self.assertTrue(result['segments'][0]['tactile_paving'])
  self.assertFalse(any('alerta' in w for w in warnings))
  self.assertNotIn('alert_surface',json.loads(core.encoded(result))['segments'][0])
 def test_real_importer_and_tamper(self):
  original=core.BASE/'workspace/exports/gragoata-1e0fb879273e4c63-1.0.1.zip';before=core.digest(original.read_bytes())
  with zipfile.ZipFile(original) as z:files={n:z.read(n) for n in z.namelist()}
  m=json.loads(files['manifest.json']);review_resources.attach(self.p,m,files);files['manifest.json']=core.encoded(m)
  files['integridade.json']=core.encoded({k:core.digest(v) for k,v in files.items() if k!='integridade.json'})
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'test-only-review.zip'
   def run():
    with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:
     for k,v in files.items():z.writestr(k,v)
    return subprocess.run(['node',str(core.BASE/'validate-app.cjs'),str(f)],capture_output=True,text=True,encoding='utf-8')
   result=run();self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(json.loads(result.stdout)['review_schemes'],1)
   index=json.loads(files['review/index.json']);files[index['schemes'][0]['path']]+=b' '
   self.assertNotEqual(run().returncode,0)
  self.assertEqual(core.digest(original.read_bytes()),before)
