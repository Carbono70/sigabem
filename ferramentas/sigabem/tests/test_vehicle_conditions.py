import unittest,sys,tempfile,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vehicle_conditions import validate
from server import Store,Problem,uid

class VehicleConditions(unittest.TestCase):
    def review(self):return {'scope':'attributes_only','evidence':'Observação informada pelo usuário','reviewed_by':'Ricardo','reviewed_at':'2026-11-15T12:00:00-03:00'}
    def test_missing_is_unknown_without_mutation(self):
        d={'caminho':True,'piso_tatil':True};before=copy.deepcopy(d);validate(d,Problem);self.assertEqual(d,before)
    def test_all_tristates_and_risks(self):
        for crossing in (None,False,True):
            for parking in (None,False,True):
                for risk in ('unknown','present','absent'):
                    validate({'vehicle_crossing':crossing,'parking_access':parking,'vehicle_risk':risk,'vehicle_conditions_review':self.review()},Problem)
    def test_explicit_absence_also_needs_evidence(self):
        with self.assertRaises(Problem):validate({'parking_access':False},Problem)
        review=self.review();review['evidence']=''
        with self.assertRaises(Problem):validate({'vehicle_crossing':True,'vehicle_conditions_review':review},Problem)
    def test_reject_numbers_and_invalid_review(self):
        for d in ({'vehicle_crossing':1},{'parking_access':'false'},{'vehicle_risk':'safe'},{'vehicle_crossing':True,'vehicle_conditions_review':{**self.review(),'scope':'walk_release'}},{'vehicle_crossing':True,'vehicle_conditions_review':{**self.review(),'reviewed_at':'today'}}):
            with self.assertRaises(Problem):validate(d,Problem)
    def test_save_and_export_preserve_route_geometry_and_restrictions(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));d={'type':'route','geometry':{'type':'LineString','coordinates':[[-43.13,-22.89],[-43.131,-22.89]]},'caminho':True,'acessivel':False,'piso_tatil':False}
            store.operate({'id':uid(),'changes':[{'id':'r','kind':'feature','layer_id':'rotas','data':d}]});r=next(e for e in store.state()['entities'] if e['id']=='r');before=copy.deepcopy(r['data']);after={**before,'vehicle_crossing':True,'parking_access':None,'vehicle_risk':'unknown','vehicle_conditions_review':self.review()}
            store.operate({'id':uid(),'changes':[{'id':'r','expected_rev':r['rev'],'data':after}]});e=next(e for e in store.geojson()['features'] if e['id']=='r');self.assertEqual(e['geometry'],before['geometry']);self.assertFalse(e['properties']['acessivel']);self.assertFalse(e['properties']['piso_tatil']);self.assertEqual(e['properties']['vehicle_risk'],'unknown');self.assertIsNone(e['properties']['parking_access'])

if __name__=='__main__':unittest.main()
