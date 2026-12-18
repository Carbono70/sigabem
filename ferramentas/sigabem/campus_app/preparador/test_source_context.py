import copy,io,json,unittest,zipfile
import core,localities,source_context,interconnection

class ContextTests(unittest.TestCase):
    def setUp(self):
        self.campus='final/GRG-FINAL-POI-GRA-NO-001';self.left='final/GRG-FINAL-POI-GRA-NO-040'
        self.portaria='final/GRG-FINAL-POI-GRA-NO-024';self.reference='final/GRG-FINAL-POI-GRA-NO-025';self.moradia='final/GRG-FINAL-REF-GRG-PMN-493032'
        nodes={'a':[0,0],'b':[.0001,0],'c':[.0002,0]}
        records=[{'id':k,'kind':'node','data':{'coordinate':v}} for k,v in nodes.items()]
        for a,b in [('a','b'),('b','c')]:records.append({'id':a+b,'kind':'feature','layer_id':'rotas','data':{'nodeA':a,'nodeB':b,'piso_tatil':True,'geometry':{'type':'LineString','coordinates':[nodes[a],nodes[b]]}}})
        for identifier,node,dest,reference in [(self.campus,'a',False,False),(self.left,'b',False,False),(self.portaria,'b',False,False),(self.reference,'b',False,True),('pics','c',True,False),('auto','b',True,False)]:
            records.append({'id':identifier,'kind':'feature','layer_id':'poi','rev':7,'data':{'name':identifier,'poi_active':True,'poi_destination':dest,'poi_reference':reference,'navigation_node_id':node,'geometry':{'type':'Point','coordinates':[.003,0] if identifier==self.left else nodes[node]},'navigation_link':{'physical_verification':'unknown','connector_geometry':'not_inferred'}}})
        records.append({'id':self.moradia,'kind':'feature','layer_id':'edificacoes-contornos','data':{'name':'Moradia Estudantil','short_name':'Moradia','poi_active':True,'poi_destination':False,'geometry':{'type':'Polygon','coordinates':[[[0,0],[.001,0],[.001,.001],[0,0]]]}}})
        records.extend([{'id':'service','kind':'relation','data':{'type':'access_service','from':self.portaria,'to':self.moradia,'review_status':'confirmed','evidence':{'source':'user_confirmation'}}},{'id':'landmark','kind':'relation','data':{'type':'landmark_reference','from':self.reference,'to':self.moradia,'review_status':'confirmed'}}])
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('manifest.json',json.dumps({'format':'gragoata-portable','project':{'id':'synthetic','revision':2388}}))
            z.writestr('records.json',json.dumps(records))
        self.p=core.new_project('D12 sintético');self.p['source']=core.import_source(archive.getvalue(),'synthetic.zip')
        self.p['selected_poi_ids']=[p['id'] for p in self.p['source']['snapshot']['pois']]
    def configured(self):
        self.p['locality_configuration']={'contract_version':localities.VERSION,'localities':[{'id':i,'name':i,'type':'area' if i=='campus' else 'building' if i=='moradia' else 'structure','operational_status':'active' if i!='campus' else 'unknown','destination_selection':'included' if i in ('pics','auto') else 'excluded'} for i in ('campus','moradia','pics','auto')],'accesses':[{'id':pid,'poi_id':pid,'availability':'unknown','navigation_enabled':'enabled','priority':'primary'} for pid in (self.campus,self.portaria,'pics','auto')],'access_services':[{'id':'s'+i,'locality_id':i,'access_id':pid,'mode':'direct','review_status':'confirmed'} for i,pid in [('campus',self.campus),('moradia',self.portaria),('pics','pics'),('auto','auto')]]}
    def test_import_preserves_explicit_evidence_and_visual_position(self):
        s=self.p['source']['snapshot'];rows=s['locality_context']['records']
        self.assertEqual(s['locality_context']['contract_version'],source_context.CONTRACT)
        self.assertEqual([r['data']['type'] for r in rows if r['kind']=='relation'],['access_service','landmark_reference'])
        poi=next(p for p in s['pois'] if p['id']==self.left)
        self.assertEqual(poi['coordinates'],[.003,0]);self.assertEqual(poi['source_node_id'],'b')
        self.assertEqual(poi['source_metadata']['navigation_link']['physical_verification'],'unknown')
        self.assertFalse(any('connector' in seg['id'] for seg in s['segments']))
    def test_shared_list_preserves_exclusions(self):
        for pid in (self.campus,self.left,self.portaria,self.reference):
            self.assertEqual(source_context.destination_state(self.p,pid),'excluded')
            self.assertEqual(source_context.origin_state(self.p,pid),'excluded')
        with self.assertRaisesRegex(ValueError,'lista compartilhada'):core.candidates(self.p,self.campus,'pics')
    def test_no_automatic_native_conversion_and_export_requires_review(self):
        self.assertNotIn('locality_configuration',self.p)
        with self.assertRaisesRegex(ValueError,'Configuração de localidades'):core.make_manifest(self.p,{'voice_info':{}})
    def test_reference_cannot_be_access(self):
        self.configured();self.p['locality_configuration']['accesses'][0].update(id=self.reference,poi_id=self.reference)
        with self.assertRaisesRegex(ValueError,'referência'):localities.validate(self.p,self.p['locality_configuration'])
    def test_wire_v3_preserves_context_and_shared_selection(self):
        self.configured();m=core.make_manifest(self.p,{'voice_info':{}})
        self.assertEqual(m['locality_navigation']['schema_version'],3)
        self.assertTrue(all(p['origin_selection']==p['destination_selection'] for p in m['locality_navigation']['localities']))
        self.assertEqual(m['compatibility']['min_app_version'],'0.14.0')
        self.assertIn('locality-roles-v1',m['compatibility']['required_features'])
        self.assertFalse(next(p for p in m['pois'] if p['id']==self.campus)['destination'])
        self.assertTrue(any(r['id']=='landmark' for r in m['locality_context']['records']))
    def test_historical_origin_exception_cannot_override_shared_list(self):
        self.configured();c=self.p['locality_configuration'];c['localities'][0]['origin_selection']='included'
        self.assertEqual(source_context.origin_state(self.p,self.campus),'excluded')
        self.assertEqual(source_context.destination_state(self.p,self.campus),'excluded')
        with self.assertRaises(ValueError):core.candidates(self.p,self.campus,'pics')
        before=copy.deepcopy(c);wire=localities.navigation_extension(self.p)
        self.assertEqual(wire['localities'][0]['origin_selection'],'excluded');self.assertEqual(c,before)
    def test_interconnection_uses_both_directions_of_shared_list(self):
        self.configured();before=copy.deepcopy(self.p);r=interconnection.check(self.p)
        self.assertEqual(r['destination_count'],2);self.assertEqual(r['pair_count'],2)
        self.assertTrue(all(x['status']=='connected' for x in r['pairs']))
        self.assertTrue(r['all_pairs_have_route']);self.assertEqual(before,self.p)
    def test_legacy_snapshot_retains_previous_contract(self):
        self.p['source']['snapshot'].pop('locality_context')
        self.assertFalse(source_context.role_review_required(self.p))
        self.assertEqual(source_context.origin_state(self.p,self.campus),'included')

if __name__=='__main__':unittest.main()
