import unittest,copy
from tatil.conformity import build,evaluate_case,validate
from tatil.geometry_evidence import apply_review
class ConformityTests(unittest.TestCase):
 def case(self,kind='junction'):
  return dict(kind=kind,candidate_occurrences=[],observed_turn_deg=None,signature='current')
 def facts(self,**kw):
  return dict(applicability='yes',evidence_complete=True,evidence_seconds=10,junction_type='two',signed_turn_deg=45,angle_error_deg=2,geometry_checked=True,alert_present='yes',width_cm=30,alert_span_cm=60,measurement_error_cm=1,layout_matches='yes',dimensions_checked=True,**kw)
 def test_turn_conversion_and_alert_dimensions(self):
  s,_,p,m=evaluate_case(self.case(),self.facts());self.assertEqual(s,'conforming');self.assertEqual(m['norm_angle_deg'],135);self.assertEqual(m['expected_alert_cm'],60);self.assertFalse(p)
 def test_crossing_angle_threshold_stays_pending(self):
  f=self.facts();f['signed_turn_deg']=30;s,_,p,_=evaluate_case(self.case(),f);self.assertEqual(s,'not_evaluated');self.assertTrue(p)
 def test_absent_alert_only_fails_after_confirmation(self):
  f=self.facts();f['alert_present']='no';s,_,_,_=evaluate_case(self.case(),f);self.assertEqual(s,'nonconforming');f['evidence_complete']=False;self.assertEqual(evaluate_case(self.case(),f)[0],'suspected')
 def test_straight_is_not_missing_required_alert(self):
  f=self.facts();f.update(signed_turn_deg=0,alert_present='no');s,_,_,m=evaluate_case(self.case(),f);self.assertEqual(s,'conforming');self.assertIs(m['alert_required'],False)
 def test_three_way_and_ninety_cm_limit(self):
  f=self.facts();f.update(junction_type='three',width_cm=30,alert_span_cm=60);self.assertEqual(evaluate_case(self.case(),f)[0],'nonconforming');f['alert_span_cm']=90;self.assertTrue(evaluate_case(self.case(),f)[2]);f['measurement_error_cm']=0;self.assertEqual(evaluate_case(self.case(),f)[0],'conforming')
 def test_manhole_not_automatic_failure(self):
  c=self.case('interference');f=dict(applicability='yes',evidence_complete=True,evidence_seconds=10,impact='no',notes='Tampa nivelada, sem interromper o direcionamento')
  self.assertEqual(evaluate_case(c,{})[0],'suspected');self.assertEqual(evaluate_case(c,f)[0],'conforming')
 def test_no_detections_not_evidence_of_compliance(self):
  self.assertEqual(evaluate_case(self.case('continuity'),{})[0],'not_evaluated')
 def test_signature_validation_and_notes(self):
  with self.assertRaises(ValueError):validate(dict(signature='old',facts={}),self.case(),100)
  with self.assertRaises(ValueError):validate(dict(signature='current',facts={'applicability':'no'}),self.case(),100)
  with self.assertRaises(ValueError):validate(dict(signature='current',facts={'width_cm':float('nan')}),self.case(),100)
 def video(self):
  return dict(geometry_review={'route_revision':1},rows=[dict(number=225,interval_seconds=[0,20],estimated_counts={'direcional':10})],video={'sha256':'x'},validations=[],reconstruction={'closed':False},scale={'tile_cm':30})
 def test_stale_reopens_conclusion_and_undo_preserves(self):
  v=self.video();c=build(v)['cases'][0];facts=dict(applicability='yes',context='sidewalk',continuity='yes',evidence_complete=True,evidence_seconds=3)
  record=validate(dict(signature=c['signature'],facts=facts),c,100)
  v['geometry_review']=apply_review(v['geometry_review'],dict(kind='conformity_review',route_revision=1,case_id=c['id'],_validated_conformity=record),100,1,1)
  self.assertEqual(build(v)['cases'][0]['status'],'conforming');v['rows'][0]['interval_seconds']=[0,25];new=build(v)['cases'][0];self.assertTrue(new['stale']);self.assertEqual(new['status'],'not_evaluated')
  undone=apply_review(v['geometry_review'],dict(kind='undo',route_revision=1),100,1,1);self.assertNotIn('conformity',undone)
 def test_closing_junction_included_and_not_from_map_angle(self):
  v=self.video();v['reconstruction']['closed']=True;c=build(v)['cases'][-1];self.assertEqual(c['kind'],'junction');self.assertIsNone(c['observed_turn_deg']);self.assertEqual(c['status'],'not_evaluated')
if __name__=='__main__':unittest.main()
