import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,Problem,uid
import conflict_review as review

class ConflictReview(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name));self.s.operate({'id':uid(),'actor':'Ricardo','session':'same','description':'Criar caminho','changes':[{'id':'path','kind':'feature','layer_id':'rotas','data':{'type':'route','piso_tatil':False,'name':'Original','observacoes':'Inicial','geometry':{'type':'LineString','coordinates':[[-43.13,-22.89],[-43.131,-22.89]]},'style':{'color':'#a75e9d','width':3}}}]})
 def tearDown(self):self.tmp.cleanup()
 def entity(self):return next(e for e in self.s.state(True)['entities'] if e['id']=='path')
 def edit(self,e,**fields):return {**copy.deepcopy(e),'expected_rev':e['rev'],'data':{**copy.deepcopy(e['data']),**fields}}
 def save(self,e,**kw):return self.s.operate({'id':uid(),'actor':'Ricardo','session':'same','description':'Editar cadastro','changes':[e],**kw})
 def conflict(self,base,proposal,**kw):
  with self.assertRaises(Problem) as caught:self.save(proposal,**kw)
  self.assertEqual(caught.exception.status,409);return caught.exception.extra['conflict_id']
 def request(self,id,choices=None):
  a=review.analyse(self.s,id,Problem);return {'id':id,'expected_project_revision':a['project_revision'],'choices':choices or {},'signatures':{e['id']:{g['key']:g['signature'] for g in e['groups']} for e in a['items']}}
 def apply(self,p):return self.s.operate({'id':uid(),'changes':p['changes'],'expected_project_revision':p['project_revision'],'resolve_conflict':p['conflict_id']})
 def test_analysis_is_read_only_and_reconstructs_three_versions_and_sources(self):
  base=self.entity();self.save(self.edit(base,name='Nome salvo'));id=self.conflict(base,self.edit(base,name='Minha proposta'));before=self.s.state(True);a=review.analyse(self.s,id,Problem);self.assertEqual(self.s.state(True),before)
  item=a['items'][0];self.assertEqual(item['base']['data']['name'],'Original');self.assertEqual(item['current']['data']['name'],'Nome salvo');self.assertEqual(item['proposal']['data']['name'],'Minha proposta');self.assertTrue(item['same_session']);self.assertEqual(item['groups'][0]['status'],'conflict')
 def test_same_field_requires_explicit_choice(self):
  base=self.entity();self.save(self.edit(base,name='Salvo'));id=self.conflict(base,self.edit(base,name='Proposta'))
  with self.assertRaises(Problem):review.prepare(self.s,self.request(id),Problem)
  p=review.prepare(self.s,self.request(id,{'path':{'field:name':'proposal'}}),Problem);self.apply(p);self.assertEqual(self.entity()['data']['name'],'Proposta')
 def test_unrelated_saved_fields_are_never_overwritten(self):
  base=self.entity();self.save(self.edit(base,observacoes='Anotação nova'));id=self.conflict(base,self.edit(base,name='Nome proposto'));p=review.prepare(self.s,self.request(id),Problem);self.assertEqual(p['changes'][0]['data']['observacoes'],'Anotação nova');op=self.apply(p);self.assertEqual(self.entity()['data']['name'],'Nome proposto');self.assertEqual(self.entity()['data']['observacoes'],'Anotação nova')
  self.s.undo({'operation_id':op['operation_id']});self.assertEqual(self.entity()['data']['name'],'Original');self.assertEqual(self.entity()['data']['observacoes'],'Anotação nova')
 def test_current_choice_produces_no_map_write(self):
  base=self.entity();self.save(self.edit(base,name='Salvo'));id=self.conflict(base,self.edit(base,name='Proposta'));before=self.s.state(True);p=review.prepare(self.s,self.request(id,{'path':{'field:name':'current'}}),Problem);self.assertEqual(p['changes'],[]);self.assertEqual(self.s.state(True),before)
 def test_equivalent_content_does_not_need_another_revision(self):
  base=self.entity();self.save(self.edit(base,name='Igual'));id=self.conflict(base,self.edit(base,name='Igual'));self.assertTrue(review.analyse(self.s,id,Problem)['already_saved']);self.assertEqual(review.prepare(self.s,self.request(id),Problem)['changes'],[])
 def test_same_facts_both_sources_preserved_without_promoting_approval(self):
  base=self.entity();fields={'vehicle_crossing':True,'vehicle_crossing_type':'other','vehicle_conditions_contract':'sigabem.vehicle-conditions/2'}
  saved={'scope':'attributes_only','evidence':'Confirmação no chat','reviewed_by':'Ricardo','reviewed_at':'2026-11-18T00:00:00Z'};proposed={**saved,'evidence':'Observação de campo','reviewed_at':'2026-11-17T23:00:00Z'}
  self.save(self.edit(base,**fields,vehicle_conditions_review=saved));id=self.conflict(base,self.edit(base,**fields,vehicle_conditions_review=proposed));a=review.analyse(self.s,id,Problem);self.assertEqual(a['items'][0]['groups'][0]['status'],'evidence_only')
  p=review.prepare(self.s,self.request(id,{'path':{'vehicles':'both'}}),Problem);self.apply(p);d=self.entity()['data'];self.assertEqual(d['vehicle_conditions_review'],saved);snapshot=d['vehicle_conditions_history'][-1];self.assertEqual(snapshot['values']['vehicle_conditions_review'],proposed);self.assertTrue(snapshot['proposal_not_previously_saved']);self.assertTrue(d['vehicle_crossing'])
 def test_removed_object_is_not_resurrected_by_old_proposal(self):
  base=self.entity();self.save({**base,'expected_rev':base['rev'],'deleted':True});id=self.conflict(base,self.edit(base,name='Antigo'));a=review.analyse(self.s,id,Problem);self.assertTrue(a['items'][0]['blocked_reason'])
  with self.assertRaises(Problem):review.prepare(self.s,self.request(id,{'path':{'field:name':'proposal'}}),Problem)
  self.assertEqual(review.prepare(self.s,self.request(id),Problem)['changes'],[]);self.assertTrue(self.entity()['deleted'])
 def test_stale_analysis_or_signature_requires_new_comparison(self):
  base=self.entity();self.save(self.edit(base,name='Salvo'));id=self.conflict(base,self.edit(base,name='Proposta'));request=self.request(id,{'path':{'field:name':'proposal'}})
  request['signatures']['path']['field:name']='stale'
  with self.assertRaises(Problem):review.prepare(self.s,request,Problem)
  request=self.request(id,{'path':{'field:name':'proposal'}});self.save(self.edit(self.entity(),observacoes='Mudou depois da comparação'))
  with self.assertRaises(Problem) as caught:review.prepare(self.s,request,Problem)
  self.assertEqual(caught.exception.status,409)
 def test_unrelated_project_revision_is_explained_without_fake_field_conflict(self):
  base=self.entity();old_revision=self.s.state()['project']['revision'];self.s.operate({'id':uid(),'changes':[{'id':'note','kind':'source','data':{'type':'test_note'}}]});id=self.conflict(base,self.edit(base,name='Nome'),expected_project_revision=old_revision);a=review.analyse(self.s,id,Problem);self.assertEqual(a['conflicting_groups'],0);self.assertEqual(a['items'][0]['groups'][0]['status'],'proposal_only');self.assertEqual(review.prepare(self.s,self.request(id),Problem)['changes'][0]['data']['name'],'Nome')
 def test_geometry_and_topology_are_one_explicit_choice(self):
  base=self.entity();saved=copy.deepcopy(base['data']['geometry']);saved['coordinates'][1][0]-=.001;proposed=copy.deepcopy(base['data']['geometry']);proposed['coordinates'][0][1]-=.001;self.save(self.edit(base,geometry=saved));id=self.conflict(base,self.edit(base,geometry=proposed));g=review.analyse(self.s,id,Problem)['items'][0]['groups'];self.assertEqual(g[0]['key'],'geometry');self.assertEqual(g[0]['status'],'conflict')
  with self.assertRaises(Problem):review.prepare(self.s,self.request(id),Problem)
 def test_unrecoverable_base_never_enables_forced_whole_record_apply(self):
  base=self.entity();proposal=self.edit(base,name='Sem base');proposal['expected_rev']=99;id=self.conflict(base,proposal);self.assertTrue(review.analyse(self.s,id,Problem)['items'][0]['blocked_reason'])
  with self.assertRaises(Problem):review.prepare(self.s,self.request(id,{'path':{'field:name':'proposal'}}),Problem)
 def test_creation_after_unrelated_change_can_be_kept_or_dropped_explicitly(self):
  revision=self.s.state()['project']['revision'];self.save(self.edit(self.entity(),observacoes='Outro ajuste'))
  new={'id':'new-note','kind':'source','expected_rev':0,'data':{'type':'note','name':'Anotação'}}
  id=self.conflict(None,new,expected_project_revision=revision)
  p=review.prepare(self.s,self.request(id,{'new-note':{'create':'current'}}),Problem);self.assertEqual(p['changes'],[])
  p=review.prepare(self.s,self.request(id,{'new-note':{'create':'proposal'}}),Problem);self.apply(p);self.assertTrue(any(e['id']=='new-note' for e in self.s.state()['entities']))

if __name__=='__main__':unittest.main()
