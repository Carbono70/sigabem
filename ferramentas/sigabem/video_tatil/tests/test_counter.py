import copy,json,tempfile,unittest,threading,urllib.request,urllib.error
from pathlib import Path
import cv2,numpy as np
from tatil.vision import regularize_joints
from tatil.alerts import find_pad,pad_grid
from tatil.pipeline import classify_patch,capture_quality
from tatil.reports import effective,save_review,read_review,export_files
from tatil.server import Handler,AppState
from http.server import ThreadingHTTPServer


def fixture():
    return {'counts':{'direcional':3,'alerta':0,'indeterminado':0},'settings':{'tile_cm':25},'blocks':[{'id':'T001','start_seconds':0,'end_seconds':2,'counts':{'direcional':3,'alerta':0,'indeterminado':0},'review_required':True,'reasons':[]}],'tiles':[]}


class CountingTests(unittest.TestCase):
    def test_weak_joint_requires_evidence(self):
        x=np.arange(850);p=np.zeros(850)
        for y in [50,210,350,475,585,690,790]:p+=30*np.exp(-((x-y)/3)**2)
        edges=[50,210,350,475,585,790]
        self.assertIn(690,regularize_joints(edges,p))
        self.assertEqual(regularize_joints(edges,np.zeros(850)),[float(v) for v in edges])
    def test_blank_not_directional(self):
        kind,_=classify_patch(np.zeros((160,140,3),np.uint8));self.assertEqual(kind,'indeterminado')
    def test_vertical_relief(self):
        image=np.full((160,140,3),50,np.uint8)
        for x in [20,60,100]:cv2.rectangle(image,(x,10),(x+15,150),(50,180,200),-1)
        self.assertEqual(classify_patch(image)[0],'direcional')
    def test_alert_grid_does_not_count_dots(self):
        image=np.full((600,600,3),110,np.uint8)
        cv2.rectangle(image,(100,100),(499,499),(55,55,170),-1)
        for x0 in [100,300]:
            for y0 in [100,300]:
                for x in range(x0+20,x0+200,40):
                    for y in range(y0+20,y0+200,40):cv2.circle(image,(x,y),8,(90,95,230),-1)
        cv2.line(image,(300,100),(300,499),(15,15,15),5);cv2.line(image,(100,300),(499,300),(15,15,15),5)
        pad=find_pad(image);self.assertIsNotNone(pad);self.assertGreater(pad['dots'],8);self.assertEqual(pad_grid(image,pad)['count'],4)
    def test_unknown_lane_is_rejected(self):
        self.assertFalse(capture_quality([np.zeros((1024,576,3),np.uint8)]*10)['usable'])


class ReviewTests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.result=fixture()
    def tearDown(self):self.temp.cleanup()
    def test_review_preserves_automatic_and_history(self):
        payload={'revision':0,'blocks':{'T001':{'counts':{'direcional':4,'alerta':0,'indeterminado':0},'reviewed':True,'note':'Conferido'}}}
        review=save_review(self.root,self.result,payload);view=effective(self.result,review)
        self.assertEqual(self.result['counts']['direcional'],3);self.assertEqual(view['counts']['direcional'],4);self.assertEqual(view['directional_nominal_m'],1.)
        self.assertEqual(read_review(self.root)['revision'],1)
        with self.assertRaises(RuntimeError):save_review(self.root,self.result,payload)
    def test_invalid_count_rejected(self):
        for bad in [-1,True,1.5,1001]:
            with self.assertRaises(ValueError):save_review(self.root,self.result,{'revision':0,'blocks':{'T001':{'counts':{'direcional':bad,'alerta':0,'indeterminado':0},'reviewed':False}}})
    def test_export_escapes_spreadsheet_formula(self):
        review={'revision':1,'blocks':{'T001':{'counts':{'direcional':3,'alerta':0,'indeterminado':0},'reviewed':True,'note':'=1+1'}}}
        export_files(self.result,self.root,review);self.assertIn("'=1+1",(self.root/'contagem.csv').read_text(encoding='utf-8-sig'))


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);cls.server.state=AppState(cls.temp.name);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start();cls.url=f'http://127.0.0.1:{cls.server.server_address[1]}'
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.server.state.pool.shutdown();cls.thread.join();cls.temp.cleanup()
    def request(self,path,headers=None,data=None):return urllib.request.urlopen(urllib.request.Request(self.url+path,headers=headers or {},data=data),timeout=5)
    def test_loopback_health(self):
        with self.request('/api/status') as response:self.assertEqual(json.load(response)['app'],'contador-tatil')
    def test_cross_origin_and_bad_host_denied(self):
        for headers in [{'Origin':'https://evil.invalid'},{'Host':'evil.invalid'}]:
            with self.assertRaises(urllib.error.HTTPError) as err:self.request('/api/status',headers)
            self.assertEqual(err.exception.code,403)
    def test_mutation_needs_local_token(self):
        with self.assertRaises(urllib.error.HTTPError) as err:self.request('/api/jobs',data=b'{}')
        self.assertEqual(err.exception.code,403)
    def test_analysis_requires_explicit_tile_size(self):
        state=self.server.state
        upload='f'*64+'.mp4'
        (state.uploads/upload).touch()
        headers={'X-Local-Token':state.token,'Content-Type':'application/json'}
        with self.assertRaises(urllib.error.HTTPError) as err:
            self.request('/api/jobs',headers,json.dumps({'upload':upload}).encode())
        self.assertEqual(err.exception.code,400)
        self.assertIn('dimensão real',json.load(err.exception)['error'])
    def test_bad_upload_extension_rejected(self):
        headers={'X-Local-Token':self.server.state.token}
        with self.assertRaises(urllib.error.HTTPError) as err:self.request('/api/upload?name=bad.exe',headers,b'test')
        self.assertEqual(err.exception.code,400)
    def test_photo_catalog_upload_edit_and_reopen(self):
        image=np.full((160,200,3),80,np.uint8)
        for x in [30,90,150]:cv2.rectangle(image,(x,10),(x+20,150),(50,150,190),-1)
        raw=cv2.imencode('.png',image)[1].tobytes();headers={'X-Local-Token':self.server.state.token}
        with self.request('/api/references?kind=direcional&name=Exemplo.png',headers,raw) as response:item=json.load(response)
        with self.request(item['preview']) as response:self.assertEqual(response.read(8),b'\x89PNG\r\n\x1a\n')
        payload=json.dumps({'label':'Modelo reutilizável','crop':[.1,.1,.9,.9]}).encode()
        with self.request('/api/references/'+item['id'],headers,payload) as response:self.assertEqual(json.load(response)['label'],'Modelo reutilizável')
        with self.request('/api/references') as response:self.assertTrue(any(x['id']==item['id'] for x in json.load(response)))
        with self.assertRaises(urllib.error.HTTPError) as err:self.request('/api/references?kind=direcional',headers,b'not-an-image')
        self.assertEqual(err.exception.code,400)

if __name__=='__main__':unittest.main()
